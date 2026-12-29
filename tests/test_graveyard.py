"""Food graveyard (#113): throwing away from cupboard, freezer and blocks, bringing back, statistics."""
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


class GraveyardTest(ServerTestCase):
    def sql(self, q, *a):
        c = sqlite3.connect(os.path.join(self.server.data, "food-tinder.db"))
        c.execute(q, a)
        c.commit()
        c.close()

    def setUp(self):
        for t in ("friedhof", "schrank", "vorrat", "block"):
            self.sql(f"DELETE FROM {t}")

    def add(self, name, n=None, unit="Dose", until=None, **b):
        self.ok(self.admin.post("/api/schrank", {"name": name, "menge": n, "einheit": unit, "haltbar_bis": until, **b}))
        return self.row(name)["id"]

    def row(self, name):
        return next((r for r in self.ok(self.admin.get("/api/schrank"))["schrank"] if r["name"] == name), None)

    def packs(self, name):
        r = self.row(name)
        return r and [(p["haltbar_bis"], p["menge"]) for p in r["chargen"]]

    def bury(self, source, iid=None, **b):
        return self.ok(self.admin.post("/api/friedhof", {"quelle": source, "id": iid, **b}))["id"]

    def back(self, gid):
        return self.admin.post(f"/api/friedhof/{gid}/zurueck", {})

    def yard(self):
        return self.ok(self.admin.get("/api/friedhof"))

    def test_one_pack(self):
        i = self.add("Kokosmilch", 2, until=day(-1000), notiz="hinten links")
        self.add("Kokosmilch", 3, until=day(300))
        g = self.bury("schrank", i, haltbar_bis=day(-1000))
        self.assertEqual(self.packs("Kokosmilch"), [(day(300), 3)], "the good pack stays")
        s = self.yard()["steine"][0]
        self.assertEqual((s["name"], s["menge"], s["einheit"], s["haltbar_bis"], s["tage"], s["am"], s["quelle"]),
                         ("Kokosmilch", 2, "Dose", day(-1000), 1000, day(0), "schrank"))
        self.ok(self.back(g))
        self.assertEqual(self.packs("Kokosmilch"), [(day(-1000), 2), (day(300), 3)])
        self.assertEqual((self.yard()["steine"], self.back(g).status), ([], 400))
        self.bury("schrank", i, haltbar_bis=day(300), menge=1)
        self.assertEqual(self.packs("Kokosmilch"), [(day(-1000), 2), (day(300), 2)], "a later pack and only a part")
        for bad in ({"haltbar_bis": day(5)}, {"haltbar_bis": day(300), "menge": 0}, {"haltbar_bis": day(300), "menge": "viel"}, {}):
            self.assertEqual(self.admin.post("/api/friedhof", {"quelle": "schrank", "id": i, **bad}).status, 400, bad)
        self.assertEqual(self.row("Kokosmilch")["menge"], 4)

    def test_back_much_later(self):
        i = self.add("Hefe", 2, until=day(-10), notiz="Tür")
        g = self.bury("schrank", i, haltbar_bis=day(-10))
        self.assertIsNone(self.row("Hefe"))
        self.add("Hefe", 5, until=day(200))
        self.ok(self.back(g))
        self.assertEqual(self.packs("Hefe"), [(day(-10), 2), (day(200), 5)], "added to what was bought since")
        g = self.bury("schrank", self.row("Hefe")["id"], haltbar_bis=day(-10))
        self.bury("schrank", self.row("Hefe")["id"], haltbar_bis=day(200))
        self.ok(self.back(g))
        self.assertEqual(self.packs("Hefe"), [(day(-10), 2)])

    def test_cupboard_journal(self):
        i = self.add("Mais", 1, until=day(-3))
        self.bury("schrank", i, haltbar_bis=day(-3))
        b = self.ok(self.admin.get("/api/schrank"))["buchungen"][0]
        self.assertEqual(b["text"], "Weggeworfen: 1 Dose Mais")
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": b["id"]}))
        self.assertEqual((self.packs("Mais"), self.yard()["steine"]), ([(day(-3), 1)], []), "undone in the cupboard: no stone either")
        g = self.bury("schrank", i, haltbar_bis=day(-3))
        self.ok(self.back(g))
        self.assertTrue(self.ok(self.admin.get("/api/schrank"))["buchungen"][0]["rueckgaengig"], "and not a second time from there")

    def test_amount_unknown(self):
        i = self.add("Zimt", None, "")
        g = self.bury("schrank", i)
        self.assertIsNone(self.row("Zimt"))
        self.assertEqual((self.yard()["steine"][0]["menge"], self.yard()["steine"][0]["tage"]), (None, None))
        self.ok(self.back(g))
        self.assertEqual(self.packs("Zimt"), [(None, None)])
        i = self.add("Zimt", None, "", day(-5))
        self.add("Zimt", None, "", day(50))
        g = self.bury("schrank", i, haltbar_bis=day(-5))
        self.assertEqual(self.packs("Zimt"), [(day(50), None)])
        self.ok(self.back(g))
        self.assertEqual(self.packs("Zimt"), [(day(-5), None), (day(50), None)])

        # thrown away with an unknown amount, bought again with a known one, brought back
        self.setUp()
        g = self.bury("schrank", self.add("Zimt", None, "g", day(-5)), haltbar_bis=day(-5))
        self.add("Zimt", 40, "g", day(90))
        self.ok(self.back(g))
        self.assertEqual(self.packs("Zimt"), [(day(90), 40)])

    def test_bad_date(self):
        fid = self.ok(self.admin.post("/api/vorrat", {"name": "Schief", "anzahl": 1, "haltbar_bis": "2027-02-30"}))[0]["id"]
        self.ok(self.admin.get("/api/haltbarkeit"))
        self.bury("vorrat", fid)
        self.assertIsNone(self.yard()["steine"][0]["tage"])

    def test_freezer_and_blocks(self):
        rows = self.ok(self.admin.post("/api/vorrat", {"name": "Chili", "anzahl": 3, "haltbar_bis": day(-2)}))
        fid = rows[0]["id"]
        one = self.bury("vorrat", fid, menge=1)
        rest = self.bury("vorrat", fid)
        self.assertEqual(self.ok(self.admin.get("/api/vorrat")), [])
        self.assertEqual([(s["menge"], s["einheit"], s["tage"]) for s in self.yard()["steine"]], [(2, "Portion", 2), (1, "Portion", 2)])
        self.assertEqual(self.admin.post("/api/friedhof", {"quelle": "vorrat", "id": fid}).status, 400)
        self.ok(self.back(rest))
        self.ok(self.back(one))
        back = self.ok(self.admin.get("/api/vorrat"))
        self.assertEqual([(r["id"], r["anzahl"], r["haltbar_bis"]) for r in back], [(fid, 3, day(-2))])

        blocks = self.ok(self.admin.post("/api/bloecke", {"eintraege": [{"beilage": "reis", "n": 4, "ml": 225, "haltbar_bis": day(-1)}]}))["bloecke"]
        bid = blocks[0]["id"]
        g = self.bury("block", bid, menge=9)
        self.assertEqual(self.ok(self.admin.get("/api/bloecke"))["bloecke"], [])
        self.assertEqual(self.yard()["steine"][0]["menge"], 4, "never more than there was")
        self.sql("DELETE FROM block")  # cleaned up after 60 days
        self.ok(self.back(g))
        b = self.ok(self.admin.get("/api/bloecke"))["bloecke"][0]
        self.assertEqual((b["id"], b["n"], b["ml"], b["haltbar_bis"]), (bid, 4, 225, day(-1)))

    def test_by_hand_and_statistics(self):
        self.assertEqual(self.yard()["statistik"], {"jahr": datetime.date.today().year, "im_jahr": 0, "gesamt": 0, "haeufig": [], "laengste": None, "seit_tagen": None})
        a = self.bury("hand", name=" Backpulver ", menge="2", einheit="Packung", haltbar_bis="2023-06")
        self.bury("hand", name="backpulver")
        self.bury("hand", name="Reis", menge=500, einheit="g", haltbar_bis=day(4))
        self.sql("UPDATE friedhof SET am=? WHERE id=?", "2024-01-01", a)
        self.sql("UPDATE friedhof SET am=? WHERE id<>?", day(-2), a)
        d = self.yard()
        s = d["statistik"]
        year = datetime.date.today().year
        self.assertEqual((s["gesamt"], s["im_jahr"], s["seit_tagen"], s["haeufig"]), (3, 2 if day(-2)[:4] == str(year) else 0, 2, [{"name": "backpulver", "n": 2}]))
        self.assertEqual(s["laengste"], {"name": "Backpulver", "tage": 185})
        self.assertEqual([x["tage"] for x in d["steine"]], [-6, None, 185])
        self.assertEqual(self.ok(self.admin.get("/api/haltbarkeit"))["friedhof"], 3)
        self.ok(self.back(a))
        self.assertIsNone(self.row("Backpulver"), "never was in the pantry")
        for bad in ({"quelle": "hand", "name": " "}, {"quelle": "hand", "name": "x", "haltbar_bis": "gestern"}, {"quelle": "x"}, {}, {"quelle": "block", "id": "x"}):
            self.assertEqual(self.admin.post("/api/friedhof", bad).status, 400, bad)

    def test_households_apart(self):
        self.bury("hand", name="Nur hier")
        h = self.ok(self.admin.post("/api/households", {"name": "Zweite", "language": "en"}))
        c = sqlite3.connect(next(os.path.join(d, f) for d, _, fs in os.walk(self.server.data) for f in fs if f.endswith(".db") and str(h["id"]) in os.path.join(d, f)[len(self.server.data):]))
        self.assertEqual(c.execute("SELECT COUNT(*) FROM friedhof").fetchone()[0], 0)
        c.close()


if __name__ == "__main__":
    unittest.main()
