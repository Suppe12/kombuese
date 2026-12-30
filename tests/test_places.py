"""Fridge, cupboard and freezer (#114): where things go, rough dates, freezing and thawing, the shopping list over all places."""
import datetime
import os
import sqlite3
import unittest

try:
    from .harness import ServerTestCase
except ImportError:
    from harness import ServerTestCase


def day(n):
    return str(datetime.date.today() + datetime.timedelta(days=n))


class PlacesTest(ServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for n, k in (("Hackfleisch", "Fleisch"), ("Milch", "Milchprodukte"), ("Butter", "Milchprodukte"), ("Reis", "Getreide"), ("Zwiebel", "Obst & Gemüse"),
                     ("Gurke", "Obst & Gemüse"), ("TK-Erbsen", "Tiefkühlware"), ("Kokosmilch", "Pflanzliche Ersatzprodukte"), ("Lauchzwiebel", "Obst & Gemüse")):
            cls.admin.post("/api/zutaten", {"name": n, "kategorie": k})

    def sql(self, q, *a):
        c = sqlite3.connect(os.path.join(self.server.data, "food-tinder.db"))
        out = c.execute(q, a).fetchall()
        c.commit()
        c.close()
        return out

    def setUp(self):
        for t in ("friedhof", "schrank", "vorrat", "einkauf", "plan", "schrank_buchung", "zutat_ort"):
            self.sql(f"DELETE FROM {t}")

    def add(self, name, n=None, unit="g", **b):
        return self.ok(self.admin.post("/api/schrank", {"name": name, "menge": n, "einheit": unit, **b}))["buchung"]

    def rows(self, name=None):
        return {(r["name"], r["ort"]): r for r in self.ok(self.admin.get("/api/schrank"))["schrank"] if name in (None, r["name"])}

    def packs(self, name, place):
        r = self.rows().get((name, place))
        return r and [(p["haltbar_bis"], p["menge"], p["ca"]) for p in r["chargen"]]

    def move(self, iid, place, **b):
        return self.admin.post(f"/api/schrank/{iid}/ort", {"ort": place, **b})

    def undo(self, bid):
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": bid}))

    def recipe(self, name, lines):
        return self.ok(self.admin.post("/api/rezepte", {"name": name, "portionen": 2, "zutaten_text": lines}))["slug"]

    def to_list(self, slug):
        self.ok(self.admin.post(f"/api/rezepte/{slug}/einkauf", {"portionen": 2}))

    def list(self):
        return {i["name"]: i for i in self.ok(self.admin.get("/api/einkauf"))["items"]}

    def test_guess(self):
        for name, place in (("Hackfleisch", "kuehl"), ("Milch", "kuehl"), ("Reis", "schrank"), ("Zwiebel", "schrank"), ("Lauchzwiebel", "kuehl"), ("TK-Erbsen", "tk"),
                            ("Kokosmilch", "schrank"), ("Spülmittel", ""), ("Eiscreme", "tk")):
            self.assertEqual(self.ok(self.admin.get("/api/schrank/vorschlag?name=" + __import__("urllib.parse").parse.quote(name)))["ort"], place, name)
        self.add("Milch", 1, "l")
        self.assertEqual(self.packs("Milch", "kuehl"), [(day(7), 1, True)], "a rough date, marked as such")
        self.add("Reis", 1, "kg")
        self.assertEqual(self.packs("Reis", "schrank"), [(None, 1, False)])
        self.add("Milch", 1, "l", haltbar_bis=day(3))
        self.assertEqual(self.packs("Milch", "kuehl"), [(day(3), 1, False), (day(7), 1, True)])
        self.add("Zwiebel", 1, "kg", ort="kuehl", haltbar_bis="")
        self.assertEqual(self.packs("Zwiebel", "kuehl"), [(None, 1, False)])
        for name, most in (("Buttermilch", 10), ("Rosenkohl", 7), ("Bärlauch", 7)):  # not as long as butter, cabbage, leek
            keeps = self.ok(self.admin.get("/api/schrank/vorschlag?name=" + __import__("urllib.parse").parse.quote(name)))["haltbar"]["kuehl"]
            self.assertLessEqual(keeps, day(most), name)
        self.sql("DELETE FROM schrank")
        self.add("Zwiebel", 2, "kg")
        self.assertIn(("Zwiebel", "kuehl"), self.rows(), "the household keeps them there")
        self.assertEqual(self.admin.post("/api/schrank", {"name": "X", "ort": "keller"}).status, 400)

    def test_freeze_and_thaw(self):
        self.add("Hackfleisch", 1000, haltbar_bis=day(1), notiz="Bio")
        i = self.rows()[("Hackfleisch", "kuehl")]["id"]
        r = self.ok(self.move(i, "tk", menge=400))
        self.assertEqual((self.packs("Hackfleisch", "kuehl"), self.packs("Hackfleisch", "tk")), ([(day(1), 600, False)], [(day(90), 400, True)]))
        self.assertEqual(self.rows()[("Hackfleisch", "tk")]["notiz"], "Bio")
        r2 = self.ok(self.move(i, "tk", neu=day(60)))
        self.assertEqual((self.packs("Hackfleisch", "kuehl"), self.packs("Hackfleisch", "tk")), (None, [(day(60), 600, False), (day(90), 400, True)]))
        self.assertEqual(self.ok(self.admin.get("/api/schrank"))["buchungen"][0]["text"], "Eingefroren: 600 g Hackfleisch")
        self.undo(r2["buchung"])
        self.undo(r["buchung"])
        self.assertEqual((self.packs("Hackfleisch", "kuehl"), self.packs("Hackfleisch", "tk")), ([(day(1), 1000, False)], None))
        self.ok(self.move(i, "tk"))
        t = self.rows()[("Hackfleisch", "tk")]["id"]
        self.ok(self.move(t, "kuehl", menge=500))
        self.assertEqual(self.packs("Hackfleisch", "kuehl"), [(day(1), 500, True)], "thawed: tomorrow")
        for bad in ({"ort": "keller"}, {"ort": "schrank", "menge": 0}, {"ort": "schrank", "menge": "x"}, {"ort": "schrank", "haltbar_bis": day(77)}):
            self.assertEqual(self.admin.post(f"/api/schrank/{t}/ort", bad).status, 400, bad)
        self.assertEqual(self.move(9999, "tk").status, 400)
        self.assertIsNone(self.ok(self.move(t, "tk"))["buchung"], "already there")

    def test_freeze_expired_and_unknown(self):
        self.add("Butter", 250, haltbar_bis=day(-2))
        self.ok(self.move(self.rows()[("Butter", "kuehl")]["id"], "tk"))
        self.assertEqual(self.packs("Butter", "tk"), [(None, 250, False)], "no long new date for something expired")
        self.add("Milch", None, "")
        i = self.rows()[("Milch", "kuehl")]["id"]
        b = self.ok(self.move(i, "tk"))["buchung"]
        self.assertEqual(self.packs("Milch", "tk"), [(day(60), None, True)])
        self.undo(b)
        self.assertEqual((self.packs("Milch", "tk"), self.packs("Milch", "kuehl")), (None, [(day(7), None, True)]))
        self.add("Milch", 2, "Stück", ort="tk", haltbar_bis=day(50))
        self.ok(self.move(i, "tk"))
        self.assertEqual(self.packs("Milch", "tk"), [(day(50), 2, False)])

    def test_thrown_away_goes_back_to_its_place(self):
        self.add("Milch", 1, "l")
        r = self.rows()[("Milch", "kuehl")]
        g = self.ok(self.admin.post("/api/friedhof", {"quelle": "schrank", "id": r["id"], "haltbar_bis": day(7)}))["id"]
        self.assertEqual(self.rows(), {})
        self.ok(self.admin.post(f"/api/friedhof/{g}/zurueck", {}))
        self.assertEqual(self.packs("Milch", "kuehl"), [(day(7), 1, True)])

    def test_cooking_takes_the_fridge_first(self):
        slug = self.recipe("Bolognese", "500 g Hackfleisch\n1 EL Milch")
        self.add("Hackfleisch", 1, "kg", ort="tk")
        self.add("Hackfleisch", 300)
        self.add("Milch", 1, "l")
        r = self.ok(self.admin.post("/api/schrank/kochen", {"slug": slug, "portionen": 2}))["schrank"]
        self.assertEqual(r["text"], "Aus dem Vorrat: 500 g Hackfleisch")
        self.assertEqual((self.packs("Hackfleisch", "kuehl"), self.packs("Hackfleisch", "tk")), (None, [(day(90), .8, True)]))
        self.undo(r["buchung"])
        self.assertEqual((self.packs("Hackfleisch", "kuehl"), self.packs("Hackfleisch", "tk")), ([(day(1), 300, True)], [(day(90), 1, True)]))

    def test_list_counts_every_place(self):
        slug = self.recipe("Frikadellen", "500 g Hackfleisch\n200 ml Milch\n1 Gurke")
        self.add("Hackfleisch", 200)
        self.add("Hackfleisch", 200, ort="tk")
        self.add("Milch", 1, "l", haltbar_bis=day(-1))
        self.add("Gurke", None, "")
        self.to_list(slug)
        items = self.list()
        self.assertEqual((items["Hackfleisch"]["checked"], items["Hackfleisch"]["menge"], items["Hackfleisch"]["note"]),
                         (False, "100 g", "gebraucht 500 g, 200 g + 200 g im Vorrat"))
        self.assertEqual((items["Milch"]["checked"], items["Milch"]["note"]), (False, ""), "expired does not count")
        self.assertEqual((items["Gurke"]["checked"], items["Gurke"]["note"]), (False, "da im Vorrat"), "fresh, amount unknown: only a hint")
        self.add("Hackfleisch", 100, ort="tk")
        self.assertTrue(self.list()["Hackfleisch"]["im_schrank"])
        self.ok(self.admin.post("/api/einkauf/neu", {"text": "Hackfleisch"}))
        by_hand = [i for i in self.ok(self.admin.get("/api/einkauf"))["items"] if i["name"] == "Hackfleisch" and not i["rezepte"]][0]
        self.assertEqual((by_hand["checked"], by_hand["vorrat"]), (False, "200 g + 300 g"), "by hand: a hint, never ticked")

    def test_list_leaves_what_is_planned(self):
        wed, other = self.recipe("Chili", "500 g Hackfleisch"), self.recipe("Lasagne", "400 g Hackfleisch")
        self.add("Hackfleisch", 600, ort="tk")
        eid = self.ok(self.admin.post("/api/plan", {"datum": day(2), "typ": "dinner", "slug": wed}))["id"]
        self.to_list(other)
        self.assertEqual((self.list()["Hackfleisch"]["checked"], self.list()["Hackfleisch"]["menge"]), (False, "300 g"), "500 g are for the chili")
        self.ok(self.admin.post(f"/api/plan/{eid}/weg"))
        self.assertTrue(self.list()["Hackfleisch"]["checked"])

    def test_lead_time(self):
        self.add("Milch", 1, "l", haltbar_bis=day(5))
        self.add("Butter", 1, "Packung", haltbar_bis=day(2))
        self.add("Reis", 1, "kg", haltbar_bis=day(5))
        d = self.ok(self.admin.get("/api/haltbarkeit"))
        self.assertEqual((d["tage"], d["tage_kuehl"]), (14, 2))
        self.assertEqual({(x["name"], x["ort"], x["bald"]) for x in d["posten"]}, {("Butter", "kuehl", True), ("Reis", "schrank", True)}, "milk for five days is normal")

    def test_scan(self):
        code = "4000417025005"
        self.sql("INSERT OR REPLACE INTO barcode(code, produkt, zutat, menge, einheit) VALUES(?,?,?,?,?)", code, "Weidemilch", "Milch", 1000, "ml")
        r = self.ok(self.admin.get("/api/barcode/" + code))
        self.assertEqual((r["ort"], r["haltbar"]["kuehl"], r["haltbar"]["schrank"]), ("kuehl", day(7), None))
        self.add("Milch", 2, "Packung", ort="tk")
        self.ok(self.admin.post("/api/barcode", {"code": code, "zutat": "Milch", "menge": 1000, "einheit": "ml", "aktion": "rein", "ort": "kuehl", "haltbar_bis": day(4)}))
        self.assertEqual((self.packs("Milch", "kuehl"), self.packs("Milch", "tk")), ([(day(4), 1000, False)], [(day(60), 2, True)]), "the frozen packs stay where they are")
        self.ok(self.admin.post("/api/barcode", {"code": code, "zutat": "Milch", "menge": 1000, "einheit": "ml", "aktion": "leer"}))
        self.assertIsNone(self.packs("Milch", "kuehl"))


if __name__ == "__main__":
    unittest.main()
