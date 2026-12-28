"""Freezer, week plan and eating belong together (#110): linked entries, reserved portions, taking out, undoing."""
import datetime
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from harness import ServerTestCase  # noqa: E402

TODAY = str(datetime.date.today())
TOMORROW = str(datetime.date.today() + datetime.timedelta(days=1))
YESTERDAY = str(datetime.date.today() - datetime.timedelta(days=1))
NW = {"kcal": 500, "protein": 30, "fett": 15, "kh": 60}


class Base(ServerTestCase):
    def freeze(self, name, n=4, **b):
        rows = self.ok(self.admin.post("/api/vorrat", {"name": name, "anzahl": n, **b}))
        return max(x["id"] for x in rows if x["name"] == name)

    def row(self, fid):
        r = next((x for x in self.ok(self.admin.get("/api/vorrat")) if x["id"] == fid), None)
        return r and (r["anzahl"], r["geplant"], r["frei"])

    def plan(self, fid, n=1, day=TODAY, status=200, **b):
        return self.ok(self.admin.post("/api/vorrat/plan", {"vorrat_id": fid, "n": n, "datum": day, "typ": "dinner", **b}), status)

    def entry(self, eid, day=TODAY):
        return next((e for e in self.ok(self.admin.get(f"/api/woche?start={day}"))["eintraege"] if e["id"] == eid), None)

    def eat(self, eid, client=None, status=200, **b):
        return self.ok((client or self.admin).post("/api/gegessen", {"mealplan_id": eid, **b}), status)

    def undo(self, eid, client=None, **b):
        return self.ok((client or self.admin).post(f"/api/gegessen/{eid}/weg", b))


class PlanTest(Base):
    def test_reserve(self):
        slug = self.recipe("Chili reserviert", naehrwerte=NW)
        fid = self.freeze("Chili reserviert", 4, recipe_slug=slug)
        p = self.plan(fid, 2, TOMORROW)
        self.assertEqual(self.row(fid), (4, 2, 2), "reserved, nothing taken out")
        e = self.entry(p["id"], TOMORROW)
        self.assertEqual((e["titel"], e["rezept"], e["gefroren"], e["text"]), ("Chili reserviert", None, True, "From the freezer: 2 servings"))
        self.assertEqual({k: e["vorrat"][k] for k in ("id", "n", "slug")}, {"id": fid, "n": 2, "slug": slug})
        self.plan(fid, 3, TOMORROW, status=400)
        self.plan(fid, 3, YESTERDAY)
        self.assertEqual(self.row(fid), (4, 2, 2), "a day that is over reserves nothing")
        self.ok(self.admin.post(f"/api/plan/{p['id']}/weg"))
        self.assertEqual(self.row(fid), (4, 0, 4))
        for bad in ({"vorrat_id": 9999}, {"n": 0}, {"n": "nan"}, {"n": "viel"}, {"datum": "morgen"}, {"vorrat_id": None}):
            r = self.admin.post("/api/vorrat/plan", {"vorrat_id": fid, "n": 1, "datum": TODAY, "typ": "lunch", **bad})
            self.assertIn(r.status, (400, 404), bad)
        self.assertEqual(self.row(fid), (4, 0, 4))

    def test_nutrients_and_reheating(self):
        slug = self.recipe("Dal gefroren", naehrwerte=NW)
        fid = self.freeze("Dal gefroren", 2)  # without a slug: found by exactly the same name
        p = self.plan(fid, 1, typ="lunch")
        m = self.ok(self.admin.get(f"/api/mahlzeit?id={p['id']}"))
        self.assertEqual((m["pro_portion"]["kcal"], m["slug"], m["vorrat"]["n"]), (500, slug, 1))
        self.assertEqual(self.ok(self.admin.get(f"/api/aufwaermen?eintrag={p['id']}"))["slug"], slug)
        day = next(d for d in self.ok(self.admin.get("/api/ernaehrung?tage=7"))["geplant"] if d["datum"] == TODAY)
        self.assertGreaterEqual(day["kcal"], 500)

    def test_link_and_unlink(self):
        slug = self.recipe("Gulasch verknüpft", portionen=4, naehrwerte=NW)
        fid = self.freeze("Gulasch verknüpft", 3, recipe_slug=slug)
        eid = self.ok(self.admin.post("/api/plan", {"datum": TODAY, "typ": "dinner", "slug": slug, "scale": 0.5, "text": "mit Brot"}))["id"]
        self.ok(self.admin.post(f"/api/plan/{eid}/vorrat", {"vorrat_id": fid, "n": 2}))
        e = self.entry(eid)
        self.assertEqual((e["rezept"], e["text"], e["vorrat"]["n"]), (None, "mit Brot", 2))
        self.assertNotIn("vorher", e["vorrat"])
        self.ok(self.admin.post(f"/api/plan/{eid}/vorrat", {"vorrat_id": fid, "n": 3}))
        self.assertEqual(self.row(fid), (3, 3, 0), "its own reservation does not count against a new amount")
        self.assertEqual(self.admin.post(f"/api/plan/{eid}/vorrat", {"vorrat_id": fid, "n": 4}).status, 400)
        self.eat(eid)
        self.assertEqual(self.admin.post(f"/api/plan/{eid}/vorrat", {}).status, 400, "eaten: undo first")
        self.undo(eid)
        self.ok(self.admin.post(f"/api/plan/{eid}/vorrat", {}))
        e = self.entry(eid)
        self.assertEqual((e["rezept"]["slug"], e["scale"], e["text"], e["vorrat"]), (slug, 0.5, "mit Brot", None), "as it was")
        self.assertEqual(self.row(fid), (3, 0, 3))
        p = self.plan(fid, 2)  # never was a recipe entry: cooked fresh instead
        self.ok(self.admin.post(f"/api/plan/{p['id']}/vorrat", {}))
        e = self.entry(p["id"])
        self.assertEqual((e["rezept"]["slug"], e["scale"], e["text"]), (slug, 0.5, ""))
        self.assertEqual(self.admin.post("/api/plan/99999/vorrat", {"vorrat_id": fid}).status, 404)

    def test_link_tells_about_the_shopping_list(self):
        slug = self.recipe("Pfanne auf der Liste", portionen=2, zutaten_text="200 g Paprika", naehrwerte=NW)
        fid = self.freeze("Pfanne auf der Liste", 2, recipe_slug=slug)
        eid = self.ok(self.admin.post("/api/plan", {"datum": TODAY, "typ": "dinner", "slug": slug}))["id"]
        link = lambda b: self.ok(self.admin.post(f"/api/plan/{eid}/vorrat", b))["liste"]  # noqa: E731
        self.assertIs(link({"vorrat_id": fid, "n": 1}), False)
        self.assertIs(link({}), False, "cooked fresh again, but nothing is on the list")
        self.ok(self.admin.post(f"/api/rezepte/{slug}/einkauf", {"portionen": 2}))
        self.assertIs(link({"vorrat_id": fid, "n": 1}), True, "still on the list")
        self.assertIs(link({}), True)


class EatTest(Base):
    def test_eat_and_undo_to_the_last(self):
        fid = self.freeze("Suppe ohne Rezept", 1, einheit="Box", notiz="scharf", haltbar_bis="2030-01-31")
        p = self.plan(fid, 1)
        r = self.eat(p["id"])
        self.assertEqual((r["kcal"], r["vorrat"]), (None, 1), "counts as eaten without figures")
        self.assertIsNone(self.row(fid))
        self.assertIsNotNone(self.entry(p["id"])["gegessen"])
        self.undo(p["id"])
        self.assertEqual(self.row(fid), (1, 1, 0), "back under the same id and still reserved")
        self.assertEqual(next(x for x in self.ok(self.admin.get("/api/vorrat")) if x["id"] == fid)["notiz"], "scharf")

    def test_reserved_portions_can_be_eaten_now(self):
        fid = self.freeze("Alles verplant", 2)
        self.plan(fid, 2, TOMORROW)
        self.plan(fid, 1, status=400)
        p = self.plan(fid, 1, jetzt=True)
        self.eat(p["id"])
        self.assertEqual(self.row(fid), (1, 2, 0))
        self.plan(fid, 2, jetzt=True, status=400)

    def test_two_people(self):
        other, m = self.member()
        fid = self.freeze("Für zwei", 4)
        eid = self.plan(fid, 2)["id"]
        self.eat(eid)
        self.assertEqual(self.row(fid), (3, 1, 2), "the second portion stays reserved")
        self.eat(eid, other)
        self.assertEqual(self.row(fid), (2, 0, 2))
        self.undo(eid)
        self.assertEqual(self.row(fid), (3, 1, 2), "only mine is back")
        self.undo(eid, alle=True)
        self.assertEqual(self.row(fid), (4, 2, 2))
        ids = [x["id"] for x in self.ok(self.admin.get("/api/ernaehrung?tage=1"))["personen"]]
        self.eat(eid, personen=ids, portionen=1, vorrat_n=3)
        self.assertEqual(self.row(fid), (1, 0, 1), "vorrat_n is for everybody together, a guest ate too")
        self.undo(eid, alle=True)
        self.assertEqual(self.row(fid), (4, 2, 2))

    def test_more_than_there_is(self):
        fid = self.freeze("Zu wenig", 1.5)
        eid = self.plan(fid, 1)["id"]
        self.assertEqual(self.eat(eid, portionen=2)["vorrat"], 1.5)
        self.undo(eid)
        self.assertEqual(self.row(fid)[0], 1.5)

    def test_gone_meanwhile(self):
        fid = self.freeze("Weggeworfen", 2)
        eid = self.plan(fid, 1)["id"]
        self.ok(self.admin.post(f"/api/vorrat/{fid}", {"anzahl": 0}))
        self.assertEqual(self.eat(eid)["vorrat"], 0)
        self.undo(eid)
        self.assertIsNone(self.row(fid))

    def test_other_entries_out_of_the_freezer(self):
        slug = self.recipe("Ofengericht", portionen=2, naehrwerte=NW, zutaten=[{"menge": 500, "einheit": "g", "name": "Nudeln"}])
        self.ok(self.admin.post("/api/zutaten", {"name": "Nudeln", "kategorie": "Getreide"}))
        self.ok(self.admin.post("/api/schrank", {"name": "Nudeln", "menge": 1000, "einheit": "g"}))
        noodles = lambda: next(x for x in self.ok(self.admin.get("/api/schrank"))["schrank"] if x["name"] == "Nudeln")["menge"]  # noqa: E731
        fid = self.freeze("Ofengericht", 5, recipe_slug=slug)
        rest = self.ok(self.admin.post("/api/plan", {"datum": TODAY, "typ": "lunch", "titel": "Rest: Ofengericht"}))["id"]
        self.eat(rest, vorrat_id=fid)
        self.assertEqual(self.row(fid)[0], 4)
        self.undo(rest)
        self.assertEqual(self.row(fid)[0], 5, "undoing puts it back, before #110 it was lost")
        eid = self.ok(self.admin.post("/api/plan", {"datum": TODAY, "typ": "dinner", "slug": slug}))["id"]
        r = self.eat(eid, vorrat_id=fid)
        self.assertEqual((r["schrank"], self.row(fid)[0], noodles()), (None, 4, 1000), "not cooked, so nothing out of the cupboard")
        self.undo(eid)
        self.eat(eid)
        self.assertEqual((self.row(fid)[0], noodles()), (5, 500), "cooked fresh")
        r = self.ok(self.admin.post("/api/gegessen", {"slug": slug, "vorrat_id": fid, "portionen": 2}))
        self.assertEqual((r["vorrat"], self.row(fid)[0]), (2, 3))
        self.assertEqual(self.admin.post("/api/gegessen", {"slug": slug, "vorrat_id": 9999}).status, 502)
        linked = self.plan(fid, 1)["id"]
        self.eat(linked)
        self.assertEqual(noodles(), 500)


# the real server with a Yazio that only writes down what it is told, nothing leaves the machine
FAKE_YAZIO = """import json, os, runpy, sys
app = {app!r}
os.chdir(app)
sys.path[0] = app
import yazio
def y(method, path, data=None):
    with open({log!r}, "a", encoding="utf-8") as f:
        f.write(json.dumps([method, path, data]) + "\\n")
yazio.configured = lambda: True
yazio._y = y
sys.argv = [os.path.join(app, "server.py")]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class YazioTest(Base):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.sent = os.path.join(tmp.name, "yazio.log")
        script = os.path.join(tmp.name, "server_fake_yazio.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(FAKE_YAZIO.format(app=os.path.dirname(harness.SERVER), log=cls.sent))
        with mock.patch.object(harness, "SERVER", script):
            super().setUpClass()

    def calls(self):
        if not os.path.exists(self.sent):
            return []
        with open(self.sent, encoding="utf-8") as f:
            out = [json.loads(x) for x in f]
        os.remove(self.sent)
        return out

    def test_logged_once_and_deleted_on_undo(self):
        slug = self.recipe("Curry für Yazio", naehrwerte=NW)
        fid = self.freeze("Curry für Yazio", 4, recipe_slug=slug)
        p = self.plan(fid, 2)
        self.assertEqual(self.calls(), [], "planning sends nothing")
        r = self.eat(p["id"], portionen=1, vorrat_n=1)
        self.assertTrue(r["yazio"])
        (method, path, data), = self.calls()
        item, = data["simple_products"]
        self.assertEqual((method, path), ("POST", "/user/consumed-items"))
        self.assertEqual((item["date"], item["daytime"], item["name"], item["nutrients"]["energy.energy"]),
                         (TODAY, "dinner", "Curry für Yazio", 500))
        self.undo(p["id"])
        self.assertEqual(self.calls(), [["DELETE", "/user/consumed-items", [item["id"]]]])
        self.assertEqual(self.row(fid), (4, 2, 2))

    def test_without_nutrients_nothing_is_sent(self):
        fid = self.freeze("Brot ohne Werte", 2)
        r = self.eat(self.plan(fid, 1)["id"])
        self.assertEqual((r["yazio"], r["vorrat"], r["kcal"]), (False, 1, None))
        self.assertNotIn("yazio_fehler", r)
        self.assertEqual(self.calls(), [])


class WeekPlanTest(Base):
    def propose(self, *entries, status=200, **b):
        return self.ok(self.admin.post("/api/wochenplan/vorschlag", {"start": "2031-03-03", "ende": "2031-03-09", "eintraege": list(entries), **b}), status)

    def test_accept(self):
        fid = self.freeze("Eintopf KI", 4)
        e = {"datum": "2031-03-03", "typ": "dinner", "vorrat_id": fid, "portionen": 2, "text": "am Vorabend auftauen"}
        r = self.propose(e, {**e, "datum": "2031-03-04", "portionen": 3}, status=400)
        self.assertIn("only 4 are free", r["error"])
        self.assertIn("not in the freezer", self.propose({**e, "vorrat_id": 9999}, status=400)["error"])
        self.propose(e, {**e, "datum": "2031-03-04"}, personen=1)
        v = self.ok(self.admin.post("/api/wochenplan/personen", {"personen": 3}))["vorschlag"]
        self.assertEqual([(x["vorrat"]["n"], x["vorrat"]["fehlt"]) for x in v["eintraege"]], [(4, 2), (0, 6)], "no more than there is")
        v = self.ok(self.admin.post("/api/wochenplan/personen", {"personen": 1}))["vorschlag"]
        self.assertEqual([x["vorrat"]["n"] for x in v["eintraege"]], [2, 2])
        self.ok(self.admin.post(f"/api/vorrat/{fid}", {"delta": -1}))  # eaten since the proposal
        r = self.ok(self.admin.post("/api/wochenplan/annehmen"))
        self.assertEqual((r["plan"], len(r["fehler"])), (2, 1))
        w = [x for x in self.ok(self.admin.get("/api/woche?start=2031-03-03"))["eintraege"] if x["titel"] == "Eintopf KI"]
        self.assertEqual([(x["vorrat"] or {}).get("n") for x in w], [2, None])
        self.assertEqual(w[0]["text"], "am Vorabend auftauen")
        self.assertEqual(self.row(fid), (3, 2, 1))

    def test_swap_leaves_the_stock_alone(self):
        old, new = self.recipe("Tauschgericht", portionen=2, naehrwerte=NW), self.recipe("Neues Gericht", portionen=2, naehrwerte=NW)
        fid = self.freeze("Tauschgericht", 2, recipe_slug=old)
        fresh = {"datum": "2031-03-05", "typ": "dinner", "slug": old, "scale": 1}
        frozen = {"datum": "2031-03-06", "typ": "dinner", "vorrat_id": fid, "portionen": 1, "text": "Tauschgericht auftauen"}
        self.propose(fresh, frozen)
        self.ok(self.admin.post("/api/wochenplan/tauschen", {"slug": old, "neu": new}))
        es = self.ok(self.admin.get("/api/wochenplan"))["vorschlag"]["eintraege"]
        self.assertEqual((es[0]["slug"], es[1]["titel"], es[1]["text"]), (new, "Tauschgericht", "Tauschgericht auftauen"))
        self.propose(fresh, frozen)
        self.ok(self.admin.post("/api/wochenplan/tauschen", {"slug": old, "wunsch": "anders"}))
        v = self.ok(self.admin.get("/api/wochenplan"))["vorschlag"]["eintraege"]
        self.propose({**fresh, "slug": new}, v[1])  # sent back as it was read; the AI's answer may still name the dish that is in the freezer


class MigrationTest(Base):
    def test_columns_come_back(self):
        db = os.path.join(self.server.data, "food-tinder.db")
        with sqlite3.connect(db) as c:
            for t in ("plan", "gegessen"):
                self.assertIn("vorrat", [r[1] for r in c.execute(f"PRAGMA table_info({t})")])
        fid = self.freeze("Gespeichert", 2)
        eid = self.plan(fid, 1)["id"]
        with sqlite3.connect(db) as c:
            link = json.loads(c.execute("SELECT vorrat FROM plan WHERE id=?", (eid,)).fetchone()[0])
        self.assertEqual(link["name"], "Gespeichert")


if __name__ == "__main__":
    unittest.main()
