"""Own web search with Anthropic: a SearXNG instead of Anthropic's web search (0.01 USD per search)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import ai  # noqa: E402
import jobs  # noqa: E402


def names(defs):
    return sorted(d.get("name") for d in defs)


class OwnSearchTest(unittest.TestCase):
    def provider(self, own):
        p = ai.AnthropicProvider.__new__(ai.AnthropicProvider)  # no SDK, no key: only the tool list
        p.own_search = own
        return p

    def test_default_uses_anthropic_search_and_fetch(self):
        s = dict(ai.DEFAULTS, provider="anthropic")
        defs, handlers = jobs.tools_for("refill", s)
        self.assertNotIn("web_search", handlers)
        server = [d for d in self.provider(False).tool_defs(defs, True) if "type" in d]
        self.assertEqual(names(server), ["web_fetch", "web_search"])

    def test_own_search_replaces_only_the_search(self):
        s = dict(ai.DEFAULTS, provider="anthropic", own_search=True, search_url="http://searxng:8080")
        defs, handlers = jobs.tools_for("refill", s)
        self.assertIn("web_search", handlers)
        self.assertNotIn("web_fetch", handlers, "pages are still read by Anthropic's web fetch (no extra charge)")
        out = self.provider(True).tool_defs(defs, True)
        self.assertEqual(names([d for d in out if "type" in d]), ["web_fetch"])
        self.assertEqual(names(out).count("web_search"), 1, "one web_search: the app's own")

    def test_without_searxng_anthropic_searches(self):
        """DuckDuckGo blocks automated searches, so without a SearXNG address nothing changes."""
        _, handlers = jobs.tools_for("refill", dict(ai.DEFAULTS, provider="anthropic", own_search=True))
        self.assertNotIn("web_search", handlers)

    def test_photo_without_web_stays_without(self):
        s = dict(ai.DEFAULTS, provider="anthropic", own_search=True)
        _, handlers = jobs.tools_for("photo", s, web=False)
        self.assertNotIn("web_search", handlers)

    def test_other_providers_unchanged(self):
        _, handlers = jobs.tools_for("refill", dict(ai.DEFAULTS, provider="openai"))
        self.assertIn("web_search", handlers)
        self.assertIn("web_fetch", handlers)


if __name__ == "__main__":
    unittest.main()
