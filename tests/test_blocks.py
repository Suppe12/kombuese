"""Frozen blocks (#103): moulds, blocks in the freezer, meals of blocks in the week plan, the recipe field bloecke.

* StockTest: moulds; blocks of a dish and of a side dish with the nutrients of their volume; own table, not the freezer list.
* MealTest: a meal of two blocks (or a block and a fresh side) is one plan entry; planning takes nothing out, eating does,
  per person, undoing puts back exactly that; nothing of it reaches the shopping list or the cupboard.
* SplitTest: the field in the recipe, by hand and by the AI job; the guess without it; two households stay apart.
"""
import time
import unittest
from datetime import date

try:
    from .harness import ServerTestCase
    from .test_pantry_photo import FakeAI, api, call, last_tool_results, say
except ImportError:
    from harness import ServerTestCase
    from test_pantry_photo import FakeAI, api, call, last_tool_results, say

TODAY = str(date.today())
BOLO = {"portionen": 4, "naehrwerte": {"kcal": 700, "protein": 40, "kh": 80, "fett": 20},
        "zutaten_text": "500 g Rinderhack\n500 g Spaghetti\n800 g Tomaten\n2 Zwiebeln", "schritte_text": "Kochen."}
SPLIT = {"eignung": "gut", "grund": "Hält gut.", "name": "Bolognese-Sauce", "ml": 1000, "beilage": "nudeln", "beilage_zutaten": ["Spaghetti"]}


class Base(ServerTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin.post("/api/household", {"language": "de"})

    def split_recipe(self, name="Spaghetti Bolognese", split=SPLIT, **more):
        return self.recipe(name, **{**BOLO, "bloecke": split, **more})

    def freeze(self, *entries):
        return self.ok(self.admin.post("/api/bloecke", {"eintraege": list(entries)}))["bloecke"]

    def stock(self, bid):
        return next((b["n"] for b in self.ok(self.admin.get("/api/bloecke"))["bloecke"] if b["id"] == bid), 0)


class DiscoverTest(Base):
    """#108: dishes for frozen blocks in the swipe stack."""
    def prompt(self, name, **args):
        if not hasattr(self.__class__, "tok"):
            self.__class__.tok = self.admin.post("/api/tokens", {"name": "mcp", "scope": "api"}).json()["token"]
        r = self.ok(self.server.client(token=self.tok).post("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "prompts/get", "params": {"name": name, "arguments": args}}))
        return "\n".join(m["content"]["text"] for m in r["result"]["messages"])

    def test_1_prompts_only_with_blocks(self):
        for job in ("refill", "import"):
            self.assertNotIn("rozen blocks", self.prompt(job), job)
        p = self.prompt("refill", meal="bloecke")
        for part in ("dishes for frozen blocks only", "blocks: true", "Always \"nein\"", "different: true"):
            self.assertIn(part, p)
        self.assertNotIn("{", p.split("Frozen blocks:")[1].split("- Real recipe pages")[0].replace('{"', ""), "no placeholder left")
        self.ok(self.admin.post("/api/bloecke/formen", {"formen": [{"ml": 250, "faecher": 4, "anzahl": 2}]}))
        self.assertIn("blocks: true", self.prompt("refill"), "with moulds every refill marks what suits")
        for job in ("import", "link", "photo"):
            p = self.prompt(job, **({"url": "https://example.org/x"} if job == "link" else {}))
            self.assertIn('{"eignung": "gut"', p, job)
            self.assertIn("beilage_zutaten", p)
        self.assertNotIn("Always \"nein\"", self.prompt("week", start="2030-01-07"))

    def test_2_refill_and_cards(self):
        self.assertEqual(self.ok(self.admin.post("/api/nachschub", {"meal": "bloecke"}))["meal"], "bloecke")
        self.ok(self.admin.post("/api/nachschub/state", {"state": "idle"}))
        self.assertEqual(self.ok(self.admin.post("/api/nachschub", {"meal": "quatsch"}))["meal"], "gemischt")
        self.ok(self.admin.post("/api/cards", [{"url": "https://example.org/dal", "title": "Dal", "bloecke": True},
                                               {"url": "https://example.org/salat", "title": "Salat", "bloecke": "ja"}]))
        cards = {c["title"]: c["bloecke"] for c in self.ok(self.admin.get("/api/stack?limit=30"))}
        self.assertEqual(cards, {"Dal": 1, "Salat": 0})


class StockTest(Base):
    def test_moulds(self):
        d = self.ok(self.admin.post("/api/bloecke/formen", {"formen": [{"ml": 250, "faecher": 4, "anzahl": 2}, {"ml": 60, "faecher": 8, "anzahl": 1}]}))
        first = d["formen"][0]
        self.assertEqual({k: first[k] for k in ("ml", "faecher", "anzahl")}, {"ml": 250, "faecher": 4, "anzahl": 2})
        d = self.ok(self.admin.post("/api/bloecke/formen", {"formen": [{**first, "anzahl": 3}]}))
        self.assertEqual(d["formen"], [{**first, "anzahl": 3}], "same mould, other number")
        for bad in ("x", [{"ml": 0, "faecher": 4}], [{"ml": 250}], [3]):
            self.assertEqual(self.admin.post("/api/bloecke/formen", {"formen": bad}).status, 400, bad)
        self.assertEqual(len(self.ok(self.admin.get("/api/bloecke"))["formen"]), 1)

    def test_nutrients_by_volume(self):
        slug = self.split_recipe()
        rows = self.freeze({"slug": slug, "n": 4, "ml": 250, "je_essen": 1}, {"beilage": "nudeln", "n": 4, "ml": 225})
        dish, side = rows[0], rows[1]
        # 4 × 700 kcal minus 500 g raw pasta (3.55 kcal per g) = 1025 kcal in 1000 ml of sauce
        self.assertEqual((dish["name"], dish["kcal"], dish["slug"]), ("Bolognese-Sauce", 256.2, slug))
        self.assertEqual((side["name"], side["beilage"], side["kcal"]), ("Nudeln", "nudeln", 266.2))
        self.assertEqual(self.ok(self.admin.get("/api/vorrat")), [], "not in the list of the freezer portions, which the AI plans with")
        self.assertEqual(self.ok(self.admin.post(f"/api/bloecke/{side['id']}", {"delta": -4}))["bloecke"][0]["id"], dish["id"])
        self.assertEqual(self.admin.post("/api/bloecke/99999", {"delta": 1}).status, 404)
        for bad in ([], [{"n": 1, "ml": 200}], [{"beilage": "reis", "n": 0, "ml": 200}], [{"beilage": "reis", "n": 1}], "x"):
            self.assertIn(self.admin.post("/api/bloecke", {"eintraege": bad}).status, (400, 404), bad)


class MealTest(Base):
    def plan(self, client=None, **b):
        return self.ok((client or self.admin).post("/api/bloecke/plan", {"datum": TODAY, "typ": "dinner", **b}))

    def entry(self, eid, client=None):
        return next(e for e in self.ok((client or self.admin).get("/api/woche"))["eintraege"] if e["id"] == eid)

    def test_eat_and_undo(self):
        slug = self.split_recipe("Bolognese zum Essen")
        dish, side = [x for x in self.freeze({"slug": slug, "n": 3, "ml": 250}, {"beilage": "nudeln", "n": 1.5, "ml": 225}) if x["n"] in (3, 1.5)]
        p = self.plan(teile=[{"id": dish["id"], "n": 1}, {"id": side["id"], "n": 1}])
        self.assertEqual(p["titel"], "Bolognese-Sauce mit Nudeln")
        self.assertEqual(self.stock(dish["id"]), 3, "planning takes nothing out")
        e = self.entry(p["id"])
        self.assertTrue(e["gefroren"])
        self.assertEqual([t["n"] for t in e["bloecke"]["teile"]], [1, 1])
        m = self.ok(self.admin.get(f"/api/mahlzeit?id={p['id']}"))
        self.assertAlmostEqual(m["pro_portion"]["kcal"], 522.4, 1)
        day = next(d for d in self.ok(self.admin.get("/api/ernaehrung?tage=7"))["geplant"] if d["datum"] == TODAY)
        self.assertGreaterEqual(day["kcal"], 522)
        self.assertEqual(self.ok(self.admin.get(f"/api/aufwaermen?eintrag={p['id']}"))["slug"], slug, "reheating of the dish")
        r = self.ok(self.admin.post("/api/gegessen", {"mealplan_id": p["id"], "portionen": 2}))
        self.assertEqual(r["kcal"], 1045)
        self.assertEqual((self.stock(dish["id"]), self.stock(side["id"])), (1, 0), "only 1.5 blocks of pasta were there")
        self.assertEqual(self.admin.post("/api/gegessen", {"mealplan_id": p["id"]}).status, 409)
        self.assertEqual(self.stock(dish["id"]), 1)
        self.ok(self.admin.post(f"/api/gegessen/{p['id']}/weg", {}))
        self.assertEqual((self.stock(dish["id"]), self.stock(side["id"])), (3, 1.5), "exactly what was taken")
        self.assertEqual(self.ok(self.admin.post(f"/api/gegessen/{p['id']}/weg", {}))["geloescht"], 0)
        self.assertEqual(self.stock(dish["id"]), 3, "undoing twice does not make blocks")

    def test_every_person_takes_a_meal(self):
        b = self.freeze({"beilage": "reis", "n": 8, "ml": 200})
        rice = next(x for x in b if x["beilage"] == "reis" and x["ml"] == 200)
        m, uid = self.member()
        me = self.ok(self.admin.get("/api/me"))["id"]
        p = self.plan(teile=[{"id": rice["id"], "n": 1.5}])
        self.assertEqual(next(x for x in self.ok(self.admin.get("/api/bloecke"))["bloecke"] if x["id"] == rice["id"])["geplant"], 1.5)
        self.ok(self.admin.post("/api/gegessen", {"mealplan_id": p["id"], "personen": [me, uid]}))
        self.assertEqual(self.stock(rice["id"]), 5)
        self.ok(m.post(f"/api/gegessen/{p['id']}/weg", {}))
        self.assertEqual(self.stock(rice["id"]), 6.5, "only the member's meal")

    def test_fresh_side_and_no_shopping(self):
        slug = self.split_recipe("Bolognese mit frischem Reis")
        dish = next(x for x in self.freeze({"slug": slug, "n": 2, "ml": 240}) if x["slug"] == slug)
        before = len(self.ok(self.admin.get("/api/einkauf"))["items"])
        p = self.plan(teile=[{"id": dish["id"], "n": 1}], frisch={"beilage": "reis", "g": 80})
        e = self.entry(p["id"])
        self.assertEqual((e["bloecke"]["frisch"]["g"], e["bloecke"]["frisch"]["kcal"]), (80, 280))
        self.assertIn("80 g Reis", e["text"])
        r = self.ok(self.admin.post("/api/gegessen", {"mealplan_id": p["id"]}))
        self.assertIsNone(r["schrank"])
        self.assertEqual(len(self.ok(self.admin.get("/api/einkauf"))["items"]), before)

    def test_without_nutrition(self):
        slug = self.split_recipe("Chili ohne Werte", {**SPLIT, "name": "Chili", "beilage": ""}, naehrwerte={})
        b = next(x for x in self.freeze({"slug": slug, "n": 2, "ml": 240}) if x["slug"] == slug)
        self.assertIsNone(b["kcal"])
        p = self.plan(teile=[{"id": b["id"], "n": 1}])
        self.assertIsNone(self.ok(self.admin.post("/api/gegessen", {"mealplan_id": p["id"]}))["kcal"])
        self.assertEqual(self.stock(b["id"]), 1)

    def test_bad_input(self):
        b = self.freeze({"beilage": "pueree", "n": 1, "ml": 200})
        mash = next(x for x in b if x["beilage"] == "pueree")["id"]
        post = lambda **x: self.admin.post("/api/bloecke/plan", {"datum": TODAY, "typ": "dinner", **x}).status
        self.assertEqual(post(teile=[{"id": mash, "n": 2}]), 400, "more than there is")
        self.assertEqual(post(teile=[{"id": 99999}]), 404)
        self.assertEqual(post(teile=[]), 400)
        self.assertEqual(post(teile=[{"id": mash}], datum="morgen"), 400)


class SplitTest(Base):
    def test_field(self):
        slug = self.split_recipe("Mit Feld")
        d = self.ok(self.admin.get(f"/api/rezepte/{slug}"))
        self.assertEqual(d["bloecke"], SPLIT)
        self.assertEqual((d["bloecke_info"]["beilage_g"], d["bloecke_info"]["nw"]["kcal"]), (500, 1025))
        self.assertNotIn("geschaetzt", d["bloecke_info"])
        self.ok(self.admin.post(f"/api/rezepte/{slug}", {"beschreibung": "neu"}))
        self.assertEqual(self.ok(self.admin.get(f"/api/rezepte/{slug}"))["bloecke"], SPLIT, "stays when something else changes")
        listed = next(r for r in self.ok(self.admin.get("/api/rezepte")) if r["slug"] == slug)
        self.assertEqual(listed["bloecke"], {"eignung": "gut", "name": "Bolognese-Sauce", "beilage": "nudeln", "grund": "Hält gut."})
        self.ok(self.admin.post(f"/api/rezepte/{slug}", {"bloecke": {"eignung": "super"}}))
        self.assertEqual(self.ok(self.admin.get(f"/api/rezepte/{slug}"))["bloecke"], {}, "unknown value: not set")

    def test_guess(self):
        i = lambda slug: self.ok(self.admin.get(f"/api/rezepte/{slug}"))["bloecke_info"]
        a = i(self.recipe("Bolognese geraten", **BOLO))
        self.assertTrue(a["geschaetzt"])
        self.assertEqual((a["beilage"], a["beilage_zutaten"], a["eignung"]), ("nudeln", ["Spaghetti"], "gut"))
        self.assertTrue(1000 <= a["ml"] <= 1600, a["ml"])
        self.assertEqual(i(self.recipe("Griechischer Salat", **BOLO))["eignung"], "nein")
        self.assertEqual(i(self.recipe("Shepherd's Pie", **BOLO))["eignung"], "nein")

    def test_job(self):
        self.recipe("Noch nicht angeschaut", **BOLO)
        worker = self.server.client(token=self.token("api")["token"])
        self.assertGreaterEqual(self.ok(self.admin.get("/api/bloecke/job"))["ohne"], 1)
        self.assertEqual(self.ok(self.admin.post("/api/bloecke/job", {}))["state"], "requested")
        self.assertEqual(self.ok(worker.get("/api/work"))["bloecke"]["state"], "requested")
        self.assertEqual(self.ok(worker.post("/api/bloecke/state", {"state": "done", "note": "1 recipe"}))["state"], "done")
        self.assertEqual(self.ok(self.admin.get("/api/status"))["bloecke"]["note"], "1 recipe")

    def test_job_in_the_app(self):
        """The run inside the app may read the recipes and save the field, and leaves alone what the household checked."""
        ai = FakeAI()
        self.addCleanup(ai.close)
        a, b = self.recipe("KI Bolognese", **BOLO), self.recipe("Von Hand", **BOLO)
        self.ok(self.admin.post(f"/api/rezepte/{b}", {"bloecke": {"eignung": "nein", "grund": "mag ich nicht", "hand": True}}))
        split = {"eignung": "gut", "grund": "bleibt saftig", "name": "Sauce", "ml": 900, "beilage": "nudeln", "beilage_zutaten": ["Spaghetti"]}
        ai.turns = [lambda _: call(api("GET", "/api/bloecke/job"), api("GET", "/api/rezepte"), api("GET", f"/api/rezepte/{a}"),
                                   api("POST", f"/api/rezepte/{a}", {"bloecke": split}), api("POST", f"/api/rezepte/{b}", {"bloecke": split})),
                    lambda _: call(api("POST", "/api/bloecke/state", {"state": "done", "note": "1 recipe"})), lambda _: say("done")]
        self.ok(self.admin.post("/api/ai", {"provider": "openai", "base_url": ai.url, "model": "fake"}))
        self.addCleanup(lambda: self.admin.post("/api/ai", {"provider": "off"}))
        self.ok(self.admin.post("/api/bloecke/job", {}))
        end = time.time() + 60
        while time.time() < end and self.ok(self.admin.get("/api/status"))["bloecke"]["state"] not in ("done", "failed"):
            time.sleep(.2)
        results = last_tool_results(ai.requests[1])
        self.assertFalse([r for r in results if "403" in r or r.startswith("ERROR")], results)
        self.assertEqual(self.ok(self.admin.get("/api/status"))["bloecke"]["state"], "done", self.server.log()[-2000:])
        self.assertEqual(self.ok(self.admin.get(f"/api/rezepte/{a}"))["bloecke"]["ml"], 900)
        self.assertEqual(self.ok(self.admin.get(f"/api/rezepte/{b}"))["bloecke"]["eignung"], "nein")

    def test_cupboard_gets_what_was_cooked(self):
        self.ok(self.admin.post("/api/zutaten", {"name": "Reis", "kategorie": "Getreide"}))
        slug = self.recipe("Reispfanne", portionen=4, zutaten_text="300 g Reis\n1 Dose Kidneybohnen")
        self.ok(self.admin.post("/api/schrank", {"name": "Reis", "menge": 1000, "einheit": "g"}))
        stock = lambda: next(x["menge"] for g in [self.ok(self.admin.get("/api/schrank"))["schrank"]] for x in g if x["name"] == "Reis")  # noqa: E731
        used = {"slug": slug, "nr": "7", "zutaten": [{"name": "Reis", "menge": 420, "einheit": "g"}]}
        self.assertTrue(self.ok(self.admin.post("/api/schrank/kochen", used))["schrank"])
        self.assertEqual(stock(), 580)
        self.assertIsNone(self.ok(self.admin.post("/api/schrank/kochen", used))["schrank"], "the same cooking only once")
        self.assertEqual(stock(), 580)
        self.assertEqual(self.admin.post("/api/schrank/kochen", {"slug": slug, "zutaten": "x"}).status, 400)


if __name__ == "__main__":
    unittest.main()
