"""Deleting a recipe: gone with its image, cookbook place and share link; plan entries keep the name."""
import unittest
from datetime import date

try:
    from .harness import ServerTestCase
except ImportError:
    from harness import ServerTestCase

PNG = b"\x89PNG\r\n\x1a\n" + b"\x01" * 100


class DeleteRecipeTest(ServerTestCase):

    def test_delete_recipe(self):
        slug = self.recipe("Alter Auflauf", zutaten_text="200 g Nudeln", schritte_text="Backen")
        keep = self.recipe("Bleibt")
        self.assertEqual(self.admin.post(f"/api/rezepte/{slug}/bild", raw=PNG, content_type="image/png").status, 200)
        token = self.ok(self.admin.post(f"/api/rezepte/{slug}/teilen", {}))["link"]["token"]
        book = self.ok(self.admin.post("/api/kochbuecher", {"name": "Winter"}))["id"]
        for s in (slug, keep):
            self.ok(self.admin.post(f"/api/kochbuecher/{book}/rezepte", {"slug": s}))
        day = date.today().isoformat()
        self.ok(self.admin.post("/api/plan", {"datum": day, "typ": "dinner", "slug": slug}))

        r = self.ok(self.admin.post(f"/api/rezepte/{slug}/weg", {}))
        self.assertEqual((r["name"], r["plan"]), ("Alter Auflauf", 1))
        self.assertEqual(self.admin.get(f"/api/rezepte/{slug}").status, 404)
        self.assertEqual(self.admin.get(f"/api/rezepte/{slug}/bild").status, 404)
        self.assertEqual(self.server.client(app_header=False).get("/s/" + token).status, 404, "share link dead")
        self.assertEqual([x["slug"] for x in self.ok(self.admin.get(f"/api/kochbuecher/{book}"))["rezepte"]], [keep])
        week = self.ok(self.admin.get(f"/api/woche?start={day}"))
        flat = str(week)
        self.assertIn("Alter Auflauf", flat, "plan keeps the name")
        self.assertNotIn(f"'slug': '{slug}'", flat)
        self.assertEqual(self.admin.post(f"/api/rezepte/{slug}/weg", {}).status, 404)
        self.assertEqual(self.admin.post("/api/rezepte/gibt-es-nicht/weg", {}).status, 404)
        self.ok(self.admin.get(f"/api/rezepte/{keep}"))


if __name__ == "__main__":
    unittest.main()
