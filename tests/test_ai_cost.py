"""#89: AI costs per request as Anthropic bills them (Haiku 5.5 costs more when one request's prompt is over 100k tokens)."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import ai  # noqa: E402


def run(model):
    r = ai.Run.__new__(ai.Run)  # no database: only the counting
    r.s = dict(ai.DEFAULTS, provider="anthropic", model=model, run_budget=0, day_budget=0)
    r.model, r.job, r.day_before = model, "test", 0.0
    r.usage = {"input_tokens": 0, "output_tokens": 0, "cache_read": 0, "cache_write": 0, "searches": 0}
    r.cost, r.turns, r.log = 0.0, 0, []
    r._store = lambda: None
    return r


class CostTest(unittest.TestCase):
    def test_haiku_long_prompt_costs_more_per_request(self):
        r = run("claude-haiku-5-5")
        r.add_usage({"input_tokens": 2_000, "cache_read": 50_000, "cache_write": 8_000, "output_tokens": 1_000, "searches": 2})
        short = (2_000 * 0.10 + 50_000 * 0.01 + 8_000 * 0.125 + 1_000 * 0.50) / 1e6 + 2 * 0.01
        self.assertAlmostEqual(r.cost, short, places=9)
        # the next request carries 120k prompt tokens: all its tokens at the higher prices, the first request keeps its price
        r.add_usage({"input_tokens": 10_000, "cache_read": 100_000, "cache_write": 10_000, "output_tokens": 2_000})
        long = (10_000 * 0.50 + 100_000 * 0.05 + 10_000 * 0.625 + 2_000 * 2.50) / 1e6
        self.assertAlmostEqual(r.cost, short + long, places=9)
        self.assertEqual(r.usage["cache_read"], 150_000)

    def test_other_models_have_one_price(self):
        r = run("claude-sonnet-5-5")
        r.add_usage({"input_tokens": 150_000, "output_tokens": 1_000})
        self.assertAlmostEqual(r.cost, (150_000 * 2.0 + 1_000 * 10.0) / 1e6, places=9)

    def test_run_budget_counts_the_sum(self):
        r = run("claude-haiku-5-5")
        r.s["run_budget"] = 0.05
        r.add_usage({"input_tokens": 90_000, "output_tokens": 10_000})  # 0.009 + 0.005
        r.check()  # 0.014: below the limit
        r.add_usage({"input_tokens": 110_000, "output_tokens": 1_000})  # 0.055 + 0.0025 at the long-prompt prices
        with self.assertRaises(ai.Budget):
            r.check()

    def test_fallback_attempts_billed_per_model(self):
        """Server-side fallback: the top-level usage only covers the answering model; usage.iterations has every attempt."""
        it = lambda t, m, i, o: NS(type=t, model=m, input_tokens=i, output_tokens=o, cache_read_input_tokens=0, cache_creation_input_tokens=0)
        fb = lambda cat: NS(type="fallback", trigger=NS(category=cat))
        r = NS(content=[fb("bio"), NS(type="text", text="x")],
               usage=NS(iterations=[it("message", "claude-sonnet-5-5", 1_000, 0), it("fallback_message", "claude-opus-5-5", 1_000, 500)]))
        parts = ai.attempts(r, "claude-sonnet-5-5")
        self.assertEqual([p["model"] for p in parts], ["claude-sonnet-5-5", "claude-opus-5-5"], "a bio refusal is billed")
        x = run("claude-sonnet-5-5")
        x.add_usage({"input_tokens": 1_000, "output_tokens": 500, "parts": parts})
        self.assertAlmostEqual(x.cost, (1_000 * 2.0 + 1_000 * 4.0 + 500 * 20.0) / 1e6, places=9)
        self.assertEqual((x.usage["input_tokens"], x.usage["output_tokens"]), (2_000, 500))
        r.content[0] = fb("cyber")  # not billed before any output
        self.assertEqual([p["model"] for p in ai.attempts(r, "claude-sonnet-5-5")], ["claude-opus-5-5"])
        r.usage.iterations[0].output_tokens = 40  # declined mid-output: billed
        self.assertEqual(len(ai.attempts(r, "claude-sonnet-5-5")), 2)
        self.assertEqual(ai.attempts(NS(content=[], usage=NS(iterations=[it("message", "claude-sonnet-5-5", 5, 5)])), "x"), [])


if __name__ == "__main__":
    unittest.main()
