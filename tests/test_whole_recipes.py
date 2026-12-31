"""Recipes made only whole (field ganz, #92) and swapping a dish in the week plan by meals, not by recipe servings.

Background: in a proposal Bircher muesli (3 jars for 3 breakfasts) was swapped for banana bread; the AI took the 3 recipe
servings over and planned a quarter loaf (62.5 g flour), and the texts still talked about the muesli.
"""
from harness import ServerTestCase

BREAD = "250 g Mehl\n3 Banane\n2 Ei"


class WholeRecipeTest(ServerTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin.post("/api/household", {"language": "de"})  # the German texts below
        cls.bread = cls.admin.post("/api/rezepte", {"name": "Bananenbrot", "portionen": 6, "zutaten_text": BREAD, "ganz": True,
                                                    "kategorien": ["Frühstück"], "naehrwerte": {"kcal": 300}}).json()["slug"]
        cls.muesli = cls.admin.post("/api/rezepte", {"name": "Bircher Müsli", "portionen": 3, "zutaten_text": "150 g Haferflocken",
                                                     "kategorien": ["Frühstück"], "naehrwerte": {"kcal": 350}}).json()["slug"]

    def items(self):
        return {i["name"]: i for i in self.ok(self.admin.get("/api/einkauf"))["items"]}

    def clear_list(self):
        ids = [i["id"] for i in self.ok(self.admin.get("/api/einkauf"))["items"]]
        if ids:
            self.ok(self.admin.post("/api/einkauf/weg", {"ids": ids}))

    def test_field_is_stored_and_listed(self):
        self.assertTrue(self.ok(self.admin.get("/api/rezepte/" + self.bread))["ganz"])
        listed = {r["slug"]: r for r in self.ok(self.admin.get("/api/rezepte"))}
        self.assertEqual((listed[self.bread]["ganz"], listed[self.muesli]["ganz"]), (True, False))
        # changing another field keeps it; only an explicit false clears it
        self.ok(self.admin.post("/api/rezepte/" + self.bread, {"beschreibung": "saftig"}))
        self.assertTrue(self.ok(self.admin.get("/api/rezepte/" + self.bread))["ganz"])

    def test_shopping_list_takes_the_whole_loaf(self):
        self.clear_list()
        self.ok(self.admin.post(f"/api/rezepte/{self.bread}/einkauf", {"portionen": 2}))  # a third of a loaf → the whole loaf
        self.assertEqual(self.items()["Mehl"]["menge"], "250 g")
        self.clear_list()
        self.ok(self.admin.post(f"/api/rezepte/{self.muesli}/einkauf", {"portionen": 1}))  # other recipes stay scaled
        self.assertEqual(self.items()["Haferflocken"]["menge"], "50 g")
        self.clear_list()

    def test_more_than_20_servings_reach_the_list_and_the_plan(self):
        """A tray of 55 cookies: the original amount used to be cut to 20 servings."""
        slug = self.ok(self.admin.post("/api/rezepte", {"name": "Plätzchen", "portionen": 55, "zutaten_text": "500 g Dinkelmehl"}))["slug"]
        self.clear_list()
        self.ok(self.admin.post(f"/api/rezepte/{slug}/einkauf", {"portionen": 55}))
        self.assertEqual(self.items()["Dinkelmehl"]["menge"], "500 g")
        self.clear_list()
        self.ok(self.admin.post(f"/api/rezepte/{slug}/plan", {"datum": "2031-04-07", "typ": "dinner", "portionen": 55}))
        entry = next(e for e in self.ok(self.admin.get("/api/woche?start=2031-04-07"))["eintraege"] if (e.get("rezept") or {}).get("slug") == slug)
        self.assertEqual(entry["scale"], 1)

    def test_plan_entry_rounds_up(self):
        pid = self.ok(self.admin.post("/api/plan", {"datum": "2031-03-03", "typ": "breakfast", "slug": self.bread, "scale": 0.25}))["id"]
        entry = next(e for e in self.ok(self.admin.get("/api/woche?start=2031-03-03"))["eintraege"] if e["id"] == pid)
        self.assertEqual(entry["scale"], 1)
        self.ok(self.admin.post(f"/api/plan/{pid}/weg"))

    def test_proposal_refuses_a_fraction_of_a_loaf(self):
        e = {"datum": "2031-01-06", "typ": "breakfast", "slug": self.bread, "scale": 0.5, "einkaufen": True}
        r = self.admin.post("/api/wochenplan/vorschlag", {"start": "2031-01-06", "eintraege": [e]})
        self.assertEqual(r.status, 400)
        self.assertIn("whole", r.json()["error"])
        self.ok(self.admin.post("/api/wochenplan/vorschlag", {"start": "2031-01-06", "eintraege": [{**e, "scale": 1}]}))

    def proposal(self):
        return {"start": "2031-01-13", "zusammenfassung": "Frühstück: Bircher Müsli für drei Tage.",
                "prep": "Sonntag: Bircher Müsli in drei Gläser füllen.",
                "eintraege": [
                    {"datum": "2031-01-12", "typ": "side", "titel": "Mealprep", "text": "Bircher Müsli ansetzen"},
                    {"datum": "2031-01-13", "typ": "breakfast", "slug": self.muesli, "scale": 1, "text": "Bircher Müsli aus dem Glas", "einkaufen": True},
                    {"datum": "2031-01-14", "typ": "breakfast", "titel": "Rest: Bircher Müsli", "text": "aus dem Kühlschrank"},
                    {"datum": "2031-01-15", "typ": "breakfast", "titel": "Rest: Bircher Müsli", "text": "aus dem Kühlschrank"}]}

    def test_swap_by_meals_takes_a_whole_loaf(self):
        """3 servings of muesli (3 breakfasts) → banana bread with 6 servings: the whole loaf, 3 servings to the freezer."""
        self.ok(self.admin.post("/api/wochenplan/vorschlag", self.proposal()))
        r = self.ok(self.admin.post("/api/wochenplan/tauschen", {"slug": self.muesli, "neu": self.bread}))
        self.assertTrue(any("Vorrat" in h for h in r["hinweise"]), r)
        v = self.ok(self.admin.get("/api/wochenplan"))["vorschlag"]
        cook = next(e for e in v["eintraege"] if e["slug"] == self.bread)
        self.assertEqual(cook["scale"], 1)
        self.assertEqual([(f["name"], f["anzahl"]) for f in v["vorrat_neu"]], [("Bananenbrot", 3)])
        texts = " ".join([v["prep"], v["zusammenfassung"]] + [f"{e['titel']} {e['text']}" for e in v["eintraege"]])
        self.assertNotIn("Bircher", texts)

    def test_ai_swap_must_rewrite_every_text(self):
        self.ok(self.admin.post("/api/wochenplan/vorschlag", self.proposal()))
        self.ok(self.admin.post("/api/wochenplan/tauschen", {"slug": self.muesli, "wunsch": "etwas Gebackenes"}))
        p = self.proposal()
        p["eintraege"][1].update(slug=self.bread, text="Bananenbrot, 2 Scheiben")
        for e in p["eintraege"][2:]:
            e["titel"] = "Rest: Bananenbrot"
        r = self.admin.post("/api/wochenplan/vorschlag", p)  # prep, summary and the Mealprep entry still name the muesli
        self.assertEqual(r.status, 400)
        self.assertIn("Bircher Müsli", r.json()["error"])
        p.update(prep="Sonntag: Bananenbrot backen.", zusammenfassung="Frühstück: Bananenbrot, der Rest wird eingefroren.")
        p["eintraege"][0]["text"] = "Bananenbrot backen"
        p["vorrat_neu"] = [{"name": "Bananenbrot", "anzahl": 3, "einheit": "Portion", "recipe_slug": self.bread}]
        self.ok(self.admin.post("/api/wochenplan/vorschlag", p))
        # still the old slug: refused as well
        self.ok(self.admin.post("/api/wochenplan/tauschen", {"slug": self.bread, "wunsch": "anders"}))
        q = self.proposal()
        q["prep"] = q["zusammenfassung"] = "x"
        q["eintraege"] = [{"datum": "2031-01-13", "typ": "breakfast", "slug": self.bread, "scale": 1}]
        self.assertEqual(self.admin.post("/api/wochenplan/vorschlag", q).status, 400)
        self.ok(self.admin.post("/api/wochenplan/state", {"state": "failed", "note": "Test"}))  # the run gives up: no more swap checks
        self.ok(self.admin.post("/api/wochenplan/vorschlag", q))

    def test_swap_hint_in_the_household_language(self):
        """#98: in an English household the hint and the stored rest note were German."""
        lang = self.ok(self.admin.get("/api/household")).get("language", "de")
        self.ok(self.admin.post("/api/household", {"language": "en"}))
        try:
            self.ok(self.admin.post("/api/wochenplan/vorschlag", self.proposal()))
            r = self.ok(self.admin.post("/api/wochenplan/tauschen", {"slug": self.muesli, "neu": self.bread}))
            self.assertEqual(r["hinweise"], ["Bananenbrot is only made whole: 3 servings more than needed, they go into the freezer afterwards"])
            f = self.ok(self.admin.get("/api/wochenplan"))["vorschlag"]["vorrat_neu"][0]
            self.assertEqual(f["notiz"], "Rest of the whole batch from 2031-01-13")
        finally:
            self.ok(self.admin.post("/api/household", {"language": lang}))
