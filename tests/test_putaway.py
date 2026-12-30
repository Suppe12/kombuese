"""Putting the shopping away (#114): ticked list, fresh things from Bring, photographed receipt; undo, repeats, two at once."""
import base64
import datetime
import json
import os
import sqlite3
import subprocess
import sys
import unittest

try:
    from .harness import ServerTestCase
    from .test_pantry_photo import PantryPhotoTest, call, api, say, png
except ImportError:
    from harness import ServerTestCase
    from test_pantry_photo import PantryPhotoTest, call, api, say, png


def day(n):
    return str(datetime.date.today() + datetime.timedelta(days=n))


class Base:
    def sql(self, q, *a):
        c = sqlite3.connect(os.path.join(self.server.data, "food-tinder.db"))
        out = c.execute(q, a).fetchall()
        c.commit()
        c.close()
        return out

    def clean(self):
        for n, k in (("Hackfleisch", "Fleisch"), ("Milch", "Milchprodukte"), ("Reis", "Getreide"), ("TK-Erbsen", "Tiefkühlware"), ("Nudeln", "Nudeln")):
            self.admin.post("/api/zutaten", {"name": n, "kategorie": k})
        for t in ("friedhof", "schrank", "vorrat", "einkauf", "plan", "schrank_buchung", "zutat_ort", "unterwegs", "bon_text"):
            self.sql(f"DELETE FROM {t}")
        self.sql("DELETE FROM meta WHERE key='kassenzettel'")
        self.ok(self.admin.post("/api/household/expiry", {"ask": True, "check": {"kuehl": 7, "schrank": 90, "tk": 90}}))

    def view(self):
        return self.ok(self.admin.get("/api/einraeumen"))

    def put(self, source, lines, **b):
        return self.ok(self.admin.post("/api/einraeumen", {"quelle": source, "posten": lines, **b}))

    def stock(self):
        return {(r["name"], r["ort"]): r for r in self.ok(self.admin.get("/api/schrank"))["schrank"]}

    def items(self):
        return [i["name"] for i in self.ok(self.admin.get("/api/einkauf"))["items"]]


class PutAwayTest(Base, ServerTestCase):
    def setUp(self):
        self.clean()

    def ticked(self, *texts):
        for t in texts:
            iid = self.ok(self.admin.post("/api/einkauf/neu", {"text": t}))["id"]
            self.ok(self.admin.post("/api/einkauf/check", {"id": iid, "checked": True}))

    def test_list_sorted_booked_and_undone(self):
        self.ticked("500 g Hackfleisch", "1 l Milch", "500 g Reis", "750 g TK-Erbsen", "Wunderkerzen")
        self.ok(self.admin.post("/api/einkauf/neu", {"text": "2 Zitronen"}))
        v = self.view()
        self.assertEqual({x["name"]: x["ort"] for x in v["liste"]},
                         {"Hackfleisch": "kuehl", "Milch": "kuehl", "Reis": "schrank", "TK-Erbsen": "tk", "Wunderkerzen": ""})
        self.assertEqual([x["grund"] for x in v["liste"] if x["name"] == "Wunderkerzen"], ["unbekannt"])
        r = self.put("liste", v["liste"], weg=v["liste_weg"], nr="a1")
        self.assertEqual(r["anzahl"], 4)
        self.assertEqual(self.items(), ["Zitronen"], "open lines stay")
        s = self.stock()
        self.assertEqual({k for k in s}, {("Hackfleisch", "kuehl"), ("Milch", "kuehl"), ("Reis", "schrank"), ("TK-Erbsen", "tk")})
        self.assertTrue(s["Hackfleisch", "kuehl"]["chargen"][0]["ca"])
        self.assertIsNone(s["Reis", "schrank"]["haltbar_bis"], "no made-up date for the cupboard")
        self.assertIsNone(self.put("liste", v["liste"], weg=v["liste_weg"], nr="a1")["buchung"], "the same click twice")
        self.assertIsNone(self.put("liste", v["liste"], weg=v["liste_weg"], nr="b2")["buchung"], "a second person with an old view")
        self.assertEqual(self.stock()["Reis", "schrank"]["menge"], 500)
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": r["buchung"]}))
        self.assertEqual(self.stock(), {})
        self.assertEqual({x["id"] for x in self.view()["liste"]}, {x["id"] for x in v["liste"]}, "lines are back under their ids, ticked")

    def test_unticked_meanwhile_stays(self):
        self.ticked("500 g Reis", "1 l Milch")
        v = self.view()
        milk = next(x["id"] for x in v["liste"] if x["name"] == "Milch")
        self.ok(self.admin.post("/api/einkauf/check", {"id": milk, "checked": False}))
        self.put("liste", v["liste"], weg=v["liste_weg"])
        self.assertEqual((self.items(), list(self.stock())), (["Milch"], [("Reis", "schrank")]))

    def test_learned_place_can_be_corrected(self):
        for place in ("tk", "schrank", "kuehl"):
            self.ticked("Wunderkerzen")
            x = self.view()["liste"][0]
            self.put("liste", [{**x, "ort": place}])
            self.assertEqual(self.ok(self.admin.get("/api/schrank/vorschlag?name=Wunderkerzen"))["ort"], place)

    def test_estimate_survives_changes(self):
        self.ok(self.admin.post("/api/schrank", {"name": "Milch", "menge": 1, "einheit": "l", "ort": "kuehl", "haltbar_bis": day(3), "ca": True}))
        self.ok(self.admin.post("/api/schrank", {"name": "Milch", "menge": 1, "einheit": "l", "ort": "kuehl", "haltbar_bis": day(6), "ca": True}))
        x = self.stock()["Milch", "kuehl"]
        self.ok(self.admin.post(f"/api/schrank/{x['id']}", {"menge": 1, "chargen": [{"haltbar_bis": day(6), "menge": 1}]}))
        self.assertEqual([(p["haltbar_bis"], p["ca"]) for p in self.stock()["Milch", "kuehl"]["chargen"]], [(day(6), True)])
        self.ok(self.admin.post(f"/api/schrank/{x['id']}", {"menge": 0.5, "einheit": "l"}))
        self.assertEqual([(p["menge"], p["ca"]) for p in self.stock()["Milch", "kuehl"]["chargen"]], [(0.5, True)])
        self.ok(self.admin.post(f"/api/schrank/{x['id']}", {"haltbar_bis": day(9)}))
        self.assertEqual([p["ca"] for p in self.stock()["Milch", "kuehl"]["chargen"]], [False], "a typed date is certain")

    def test_freezer_row_comes_back_under_its_id(self):
        row = self.ok(self.admin.post("/api/vorrat", {"name": "Chili", "anzahl": 2}))
        fid = self.sql("SELECT id FROM vorrat")[0][0]
        self.ok(self.admin.post(f"/api/vorrat/{fid}", {"anzahl": 0}))
        self.ok(self.admin.post("/api/vorrat", {"id": fid, "name": "Chili", "anzahl": 2}))
        self.assertEqual(self.sql("SELECT id, anzahl FROM vorrat"), [(fid, 2)], row)
        self.ok(self.admin.post("/api/vorrat", {"id": fid, "name": "Suppe", "anzahl": 1}))
        self.assertEqual(len(self.sql("SELECT id FROM vorrat")), 2, "a taken id is not overwritten")

    def test_nothing_put_away_still_empties_and_undoes(self):
        self.ticked("Wunderkerzen")
        v = self.view()
        r = self.put("liste", v["liste"], weg=v["liste_weg"])
        self.assertEqual((r["anzahl"], self.items()), (0, []))
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": r["buchung"]}))
        self.assertEqual(self.items(), ["Wunderkerzen"])

    def test_same_ingredient_twice_adds_up(self):
        self.ticked("500 g Reis", "1 Packung Reis")
        v = self.view()
        for x in v["liste"]:
            x.update(menge=500, einheit="g", ort="schrank")
        self.put("liste", v["liste"])
        self.assertEqual(self.stock()["Reis", "schrank"]["menge"], 1000)

    def test_corrected_place_and_date(self):
        self.ticked("500 g Hackfleisch")
        x = self.view()["liste"][0]
        self.put("liste", [{**x, "ort": "tk", "haltbar_bis": day(90), "ca": False}])
        p = self.stock()["Hackfleisch", "tk"]
        self.assertEqual((p["haltbar_bis"], p["chargen"][0]["ca"]), (day(90), False))
        self.ticked("500 g Hackfleisch")
        self.assertEqual(self.view()["liste"][0]["vorschlag"], "kuehl", "frozen once is no habit")

    def test_bring_fresh_waits(self):
        self.sql("INSERT INTO unterwegs(name, menge, einheit, gesendet, gekauft) VALUES('Milch', 1, 'l', ?, ?)", day(0), day(0))
        self.sql("INSERT INTO unterwegs(name, menge, einheit, gesendet) VALUES('Hackfleisch', 500, 'g', ?)", day(0))
        self.assertEqual(self.ok(self.admin.get("/api/haltbarkeit"))["einraeumen"], {"bring": 1, "bon": 0})
        v = self.view()["bring"]
        self.assertEqual([(x["name"], x["ort"]) for x in v], [("Milch", "kuehl")])
        r = self.put("bring", v)
        self.assertEqual([k for k in self.stock()], [("Milch", "kuehl")])
        self.assertEqual(self.sql("SELECT name FROM unterwegs"), [("Hackfleisch",)])
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": r["buchung"]}))
        self.assertEqual(len(self.view()["bring"]), 1)
        self.ok(self.admin.post("/api/einraeumen/verwerfen", {"quelle": "bring", "nie": True}))
        self.assertEqual(self.view()["bring"], [])
        self.assertFalse(self.ok(self.admin.get("/api/household"))["putaway_ask"])

    def test_bad_input(self):
        self.ticked("Reis")
        x = self.view()["liste"][0]
        for b in ({"quelle": "x", "posten": []}, {"quelle": "liste"}, {"quelle": "liste", "posten": [1]}, {"quelle": "liste", "posten": [{**x, "ort": "keller"}]},
                  {"quelle": "liste", "posten": [{**x, "ort": "schrank", "menge": "viel"}]}, {"quelle": "liste", "posten": [{**x, "ort": "tk", "haltbar_bis": "2027-02-30"}]},
                  {"quelle": "liste", "posten": [{**x, "ort": "schrank", "menge": "nan"}]}, {"quelle": "liste", "posten": [{**x, "name": ""}]}):
            self.assertEqual(self.admin.post("/api/einraeumen", b).status, 400, b)
        self.assertEqual(self.items(), ["Reis"])

    def bring(self, sent, purchase=(), recently=()):
        """Send lines to a made-up Bring list, then look what was ticked off there."""
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import store, pantry; b = json.loads(sys.stdin.read())\n"
                "pantry.remember_sent(b['sent'])\n"
                "print(json.dumps(pantry.check_purchases(lambda: {k: [{'name': n} for n in b[k]] for k in ('purchase', 'recently')}, force=True)))")
        app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code, app], input=json.dumps({"sent": sent, "purchase": purchase, "recently": recently}),
                           env={**os.environ, **self.server.env}, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["gebucht"]

    def test_bring_shelf_stable_at_once_fresh_asks(self):
        sent = [{"name": "Milch", "menge": 1, "einheit": "l"}, {"name": "Reis", "menge": 500, "einheit": "g"}, {"name": "Hackfleisch", "menge": 500, "einheit": "g"},
                {"name": "TK-Erbsen", "menge": 1, "einheit": "Packung"}, {"name": "Spülmittel"}]
        self.assertEqual(self.bring(sent, ["Milch", "Reis", "Hackfleisch", "TK-Erbsen"]), [])
        self.assertEqual(self.bring([], ["Hackfleisch"], ["Milch", "Reis", "TK-Erbsen"]), ["500 g Reis"])
        self.assertEqual(list(self.stock()), [("Reis", "schrank")])
        self.assertEqual({x["name"]: x["ort"] for x in self.view()["bring"]}, {"Milch": "kuehl", "TK-Erbsen": "tk"})
        self.assertEqual(self.bring([], ["Hackfleisch"], ["Milch", "Reis", "TK-Erbsen"]), [], "only once")
        self.assertEqual(self.sql("SELECT name FROM unterwegs WHERE gekauft IS NULL"), [("Hackfleisch",)])
        self.ok(self.admin.post("/api/household/expiry", {"ask": False}))
        self.bring([], [], ["Hackfleisch"])
        self.assertEqual(self.sql("SELECT name FROM unterwegs WHERE name='Hackfleisch'"), [], "sent before, but nobody wants to be asked any more")
        self.sql("DELETE FROM unterwegs")
        self.bring(sent, ["Milch", "Reis"])
        self.assertEqual(self.sql("SELECT name FROM unterwegs"), [("Reis",)])

    def test_stock_check(self):
        due = lambda: {x["ort"]: x["anzahl"] for x in self.ok(self.admin.get("/api/haltbarkeit"))["check"]}  # noqa: E731
        look = lambda p: [x["name"] for x in self.ok(self.admin.get("/api/schrank/check?ort=" + p))["posten"]]  # noqa: E731
        self.sql("DELETE FROM meta WHERE key='vorrat_check'")
        for name, place in (("Milch", "kuehl"), ("Hackfleisch", "kuehl"), ("Reis", "schrank"), ("TK-Erbsen", "tk")):
            self.ok(self.admin.post("/api/schrank", {"name": name, "menge": 500, "einheit": "g", "ort": place}))
        self.ok(self.admin.post("/api/vorrat", {"name": "Chili", "anzahl": 2}))
        self.assertEqual(due(), {}, "all of it is new")
        self.assertEqual(look("kuehl"), ["Hackfleisch", "Milch"], "by hand: everything")
        self.sql("UPDATE schrank SET geaendert=? WHERE name IN ('Milch', 'Reis')", day(-8))
        self.sql("UPDATE vorrat SET geaendert=?", day(-91))
        self.assertEqual(due(), {"kuehl": 1, "tk": 1})
        self.assertEqual((look("kuehl"), look("tk")), (["Milch"], ["Chili"]))
        self.ok(self.admin.post("/api/schrank/check", {"ort": "kuehl"}))
        self.assertEqual(due(), {"tk": 1})
        s = self.ok(self.admin.post("/api/household/expiry", {"check": {"tk": 0, "schrank": 7}, "ask": False}))
        self.assertEqual((s["check"], s["ask"], s["days"]), ({"kuehl": 7, "schrank": 7, "tk": 0}, False, 14))
        self.assertEqual(due(), {"schrank": 1})
        for b in ({"check": {"keller": 3}}, {"check": {"tk": -1}}, {"check": 5}):
            self.assertEqual(self.admin.post("/api/household/expiry", b).status, 400, b)
        self.assertEqual(self.admin.get("/api/schrank/check?ort=x").status, 400)
        self.assertEqual(self.admin.post("/api/schrank/check", {"ort": "x"}).status, 400)

    def test_receipt_endpoint_needs_a_running_job(self):
        self.assertEqual(self.admin.post("/api/fotoimport/bon", {"posten": [{"name": "Milch"}]}).status, 409)


class ReceiptTest(Base, PantryPhotoTest):
    """Runs only its own tests, the class it inherits from brings the fake AI."""
    def setUp(self):
        super().setUp()
        self.clean()

    def read(self, lines, seen=None):
        self.use_ai()

        def first(body):
            if seen is not None:
                seen["task"] = body["messages"][1]["content"][0]["text"]
            return call(api("POST", "/api/fotoimport/bon", {"posten": lines}))
        self.ai.turns = [first, lambda b: say("ok")]
        self.ok(self.admin.post("/api/fotoimport", {"bilder": [{"daten": base64.b64encode(png()).decode()}], "art": "bon"}))
        return self.wait("/api/fotoimport", None)

    def test_receipt(self):
        self.sql("INSERT INTO unterwegs(name, menge, einheit, gesendet, gekauft) VALUES('Milch', 1, 'l', ?, ?)", day(0), day(0))
        self.sql("INSERT INTO unterwegs(name, menge, einheit, gesendet) VALUES('Reis', 1, 'Packung', ?)", day(0))
        self.ok(self.admin.post("/api/einkauf/neu", {"text": "500 g Hackfleisch"}))
        seen = {}
        lines = [{"text": "JA! HMI 3,5%", "name": "Milch", "menge": 2, "einheit": "l", "kategorie": "Milchprodukte", "sicher": True},
                 {"text": "RI HACK GEM", "name": "Hackfleisch", "menge": 500, "einheit": "g", "kategorie": "Fleisch", "sicher": True},
                 {"text": "REIS BASM", "name": "Reis", "menge": 1, "einheit": "Packung", "kategorie": "Quatsch", "sicher": True},
                 {"text": "BIO XY 200", "name": "Tofu", "menge": 200, "einheit": "g", "sicher": False}]
        st = self.read(lines, seen)
        self.assertEqual((st["state"], st["art"]), ("done", "bon"), st)
        self.assertIn("receipt", seen["task"])
        self.assertIn("Hackfleisch", seen["task"])  # the names of the household
        self.assertEqual(self.admin.get("/api/fotoimport/bild/1").status, 404)
        self.assertEqual(self.stock(), {}, "nothing is booked before the OK")
        v = self.view()["bon"]
        self.assertEqual([(x["name"], x["ort"], x["sicher"]) for x in v], [("Milch", "kuehl", True), ("Hackfleisch", "kuehl", True), ("Reis", "schrank", True), ("Tofu", v[3]["ort"], False)])
        v[3].update(name="Räuchertofu", ort="kuehl", kategorie="Tofu & Co")
        r = self.put("bon", v)
        self.assertEqual(r["anzahl"], 4)
        self.assertEqual((self.items(), self.sql("SELECT * FROM unterwegs"), self.view()["bon"]), ([], [], []), "not a second time through list or Bring")
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": r["buchung"]}))
        self.assertEqual((self.items(), len(self.sql("SELECT * FROM unterwegs")), len(self.view()["bon"]), self.stock()), (["Hackfleisch"], 2, 4, {}))
        # the next receipt knows the line, and is added to the one that waits
        self.read([{"text": "BIO XY 200", "name": "Tofu", "menge": 200, "einheit": "g", "sicher": False}])
        x = self.view()["bon"]
        self.assertEqual((len(x), x[4]["name"], x[4]["sicher"]), (5, "Räuchertofu", True))
        self.assertEqual(len({y["id"] for y in x}), 5)

    def test_already_booked_through_bring(self):
        self.ok(self.admin.post("/api/schrank", {"name": "Reis", "menge": 500, "einheit": "g"}))
        self.sql("UPDATE schrank_buchung SET art='kauf'")
        self.read([{"text": "REIS", "name": "Reis", "menge": 500, "einheit": "g", "sicher": True}])
        x = self.view()["bon"][0]
        self.assertEqual((x["ort"], x["grund"], x["vorschlag"]), ("", "gebucht", "schrank"))

    def test_after_the_list_or_another_receipt(self):
        self.ok(self.admin.post("/api/einkauf/neu", {"text": "500 g Reis"}))
        self.sql("UPDATE einkauf SET checked=1, manuell=1")
        self.put("liste", self.view()["liste"])
        rice = [{"text": "REIS", "name": "Reis", "menge": 500, "einheit": "g", "sicher": True}]
        self.read(rice)
        self.assertEqual(self.view()["bon"][0]["grund"], "gebucht")
        self.put("bon", [{**self.view()["bon"][0], "ort": ""}])
        self.sql("DELETE FROM schrank_buchung")
        self.read(rice)
        self.put("bon", self.view()["bon"])
        self.read(rice)
        self.assertEqual(self.view()["bon"][0]["ort"], "schrank", "the next receipt is another purchase")

    def test_after_the_scanner(self):
        pack = {"code": "4000417025005", "zutat": "Reis", "menge": 500, "einheit": "g"}
        rice = [{"text": "REIS", "name": "Reis", "menge": 500, "einheit": "g", "sicher": True}]
        self.ok(self.admin.post("/api/schrank", {"name": "Reis", "menge": 1000, "einheit": "g"}))
        self.ok(self.admin.post("/api/barcode", {**pack, "aktion": "leer"}))
        self.read(rice)
        self.assertEqual(self.view()["bon"][0]["ort"], "schrank", "a pack that was used up is no purchase")
        self.ok(self.admin.post("/api/barcode", {**pack, "aktion": "rein"}))
        self.assertEqual(self.view()["bon"][0]["grund"], "gebucht")

    def test_scanner_finds_every_place(self):
        for place in ("kuehl", "tk"):
            self.ok(self.admin.post("/api/barcode", {"code": "4000417025005", "zutat": "Milch", "menge": 500, "einheit": "ml", "aktion": "rein", "ort": place}))
            self.assertEqual(list(self.stock()), [("Milch", place)])
            self.ok(self.admin.post("/api/barcode", {"code": "4000417025005", "zutat": "Milch", "menge": 500, "einheit": "ml", "aktion": "leer"}))
            self.assertEqual(self.stock(), {}, place)

    def test_guess_left_alone_is_asked_again(self):
        line = [{"text": "GQ XY", "name": "Tofu", "menge": 1, "einheit": "Packung", "sicher": False}]
        self.read(line)
        self.put("bon", [{**self.view()["bon"][0], "ort": ""}])
        self.read(line)
        self.assertFalse(self.view()["bon"][0]["sicher"])
        self.put("bon", [{**self.view()["bon"][0], "ort": "kuehl"}])
        self.read(line)
        self.assertTrue(self.view()["bon"][0]["sicher"])

    def test_done_twice(self):
        self.use_ai()
        self.ai.turns = [lambda b: call(api("POST", "/api/fotoimport/bon", {"posten": [{"name": "Milch"}]}), api("POST", "/api/fotoimport/state", {"state": "done"})), lambda b: say("ok")]
        self.ok(self.admin.post("/api/fotoimport", {"bilder": [{"daten": base64.b64encode(png()).decode()}], "art": "bon"}))
        self.assertEqual(self.wait("/api/fotoimport", None)["state"], "done")
        self.assertEqual(self.ok(self.admin.post("/api/fotoimport/state", {"state": "done"}))["state"], "done")

    def test_no_receipt(self):
        self.use_ai()
        self.ai.turns = [lambda b: call(api("POST", "/api/fotoimport/state", {"state": "failed", "note": "NO_RECEIPT: a cat"})), lambda b: say("ok")]
        self.ok(self.admin.post("/api/fotoimport", {"bilder": [{"daten": base64.b64encode(png()).decode()}], "art": "bon"}))
        st = self.wait("/api/fotoimport", None)
        self.assertEqual((st["state"], st.get("grund"), st["note"]), ("failed", "kein_bon", "a cat"))


def load_tests(loader, _tests, _pattern):
    suite = unittest.TestSuite(loader.loadTestsFromTestCase(PutAwayTest))
    suite.addTests(ReceiptTest(n) for n in ("test_receipt", "test_already_booked_through_bring", "test_no_receipt", "test_after_the_list_or_another_receipt",
                                             "test_guess_left_alone_is_asked_again", "test_done_twice", "test_after_the_scanner",
                                             "test_scanner_finds_every_place"))
    return suite


if __name__ == "__main__":
    unittest.main()
