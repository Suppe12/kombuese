"""„Doch nicht“ (✕) in the saved list can be undone while the card is not imported."""
import unittest

try:
    from .harness import ServerTestCase
except ImportError:
    from harness import ServerTestCase


class DropLikeUndoTest(ServerTestCase):

    def test_undo_drop_like(self):
        tok = self.ok(self.admin.post("/api/tokens", {"name": "karten", "scope": "api"}))["token"]
        cid = self.ok(self.server.client(token=tok).post("/api/cards", [{"url": "https://example.org/r/gnocchi", "title": "Gnocchi"}]))["added"][0]
        self.ok(self.admin.post("/api/swipe", {"id": cid, "action": "like"}))
        self.ok(self.admin.post(f"/api/cards/{cid}/plan", {"plan": 1}))
        r = self.ok(self.admin.post(f"/api/cards/{cid}/nope", {}))
        self.assertEqual(r["vorher"], {"status": "like", "plan": 1})
        self.assertNotIn(cid, [x["id"] for x in self.ok(self.admin.get("/api/likes"))])
        self.ok(self.admin.post(f"/api/cards/{cid}/zurueck", r["vorher"]))
        back = {x["id"]: x for x in self.ok(self.admin.get("/api/likes"))}
        self.assertEqual((back[cid]["status"], back[cid]["plan"]), ("like", 1), "back with its star")
        self.assertEqual(self.admin.post(f"/api/cards/{cid}/zurueck", r["vorher"]).status, 409, "only a nope comes back")
        self.assertIsNone(self.ok(self.admin.post(f"/api/cards/{cid + 99}/nope", {}))["vorher"])
        # an imported card stays imported
        self.ok(self.server.client(token=tok).post(f"/api/cards/{cid}/mealie", {"slug": "gnocchi"}))
        self.assertEqual(self.admin.post(f"/api/cards/{cid}/zurueck", {"status": "like"}).status, 409)


if __name__ == "__main__":
    unittest.main()
