"""Meal prep run inside the app: the run's own token must reach /api/mealprep (it once matched the ban on /api/me)."""
import os
import re
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import households  # noqa: E402
import jobs  # noqa: E402

try:
    from .harness import ServerTestCase
    from .test_pantry_photo import FakeAI, api, call, last_tool_results, say
except ImportError:
    from harness import ServerTestCase
    from test_pantry_photo import FakeAI, api, call, last_tool_results, say

DAY = "2026-12-27"


class AgentPathsTest(unittest.TestCase):
    def test_no_allowed_path_is_banned(self):
        for job, allow in jobs.ALLOW.items():
            for method, patterns in allow.items():
                for p in patterns:
                    path = re.sub(r"\(([a-z]+)\|.*?\)", r"\1", p.replace(jobs.S, "a").replace(r"\d+", "1").replace("(/a)?", "/a"))
                    self.assertFalse(households.agent_banned(path), f"{job}: {method} {p} → {path}")

    def test_accounts_and_settings_stay_banned(self):
        for p in ("/api/me", "/api/me/password", "/api/me/tour", "/api/members/1", "/api/users", "/api/users/1", "/api/tokens", "/api/ai",
                  "/api/ai/test", "/api/ai/runs/1", "/api/integrations/ntfy", "/api/notify", "/api/backup", "/api/backup/import",
                  "/api/household", "/api/household/sharing", "/api/households", "/api/households/pool", "/api/households/2/ai",
                  "/api/invites", "/api/push/key", "/", "/rezept/a", "/kalender.ics"):
            self.assertTrue(households.agent_banned(p), p)


class MealprepRunTest(ServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ai = FakeAI()
        cls.addClassCleanup(cls.ai.close)

    def job(self):
        return self.ok(self.admin.get(f"/api/mealprep?datum={DAY}"))

    def run_job(self, *turns):
        self.ai.turns, self.ai.requests = list(turns), []
        self.ok(self.admin.post("/api/ai", {"provider": "openai", "base_url": self.ai.url, "model": "fake"}))
        self.ok(self.admin.post("/api/mealprep", {"datum": DAY}))
        end = time.time() + 60
        while time.time() < end:
            d = self.job()
            if d["status"]["state"] in ("done", "failed") and len(self.ai.requests) >= len(turns):
                return d
            time.sleep(0.2)
        self.fail(f"{self.job()}\n{self.server.log()[-3000:]}")

    def test_1_schedule_is_saved(self):
        slug = self.recipe("Linsensuppe", portionen=4, zutaten_text="250 g rote Linsen")
        plan = {"datum": DAY, "titel": "Meal prep", "rezepte": [{"slug": slug, "name": "Linsensuppe", "portionen": "4"}],
                "schritte": [{"titel": "Kochen", "text": "Linsen kochen", "rezepte": [slug]}]}
        d = self.run_job(lambda b: call(api("GET", "/api/mealprep"), api("POST", "/api/mealprep/ablauf", plan)), lambda b: say("done"))
        results = last_tool_results(self.ai.requests[1])
        self.assertFalse([r for r in results if "403" in r or r.startswith("ERROR")], results)
        self.assertEqual(d["status"]["state"], "done")
        self.assertEqual(len(d["ablauf"]["schritte"]), 1)

    def test_2_run_reports_why_it_failed(self):
        d = self.run_job(lambda b: call(api("POST", "/api/mealprep/state", {"state": "failed", "note": "no prep day"})), lambda b: say("stopped"))
        self.assertEqual((d["status"]["state"], d["status"]["note"]), ("failed", "no prep day"))


if __name__ == "__main__":
    unittest.main()
