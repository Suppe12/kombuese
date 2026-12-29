"""What do we eat today (#112) and the thaw reminder in the evening (#111)."""
import datetime
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from harness import ServerTestCase  # noqa: E402

APP = os.path.dirname(harness.SERVER)
sys.path.insert(0, APP)
import tonight  # noqa: E402


def day(n):
    return str(datetime.date.today() + datetime.timedelta(days=n))


class Base(ServerTestCase):
    def freeze(self, name, n=4, **b):
        rows = self.ok(self.admin.post("/api/vorrat", {"name": name, "anzahl": n, **b}))
        return max(x["id"] for x in rows if x["name"] == name)

    def plan(self, fid, n=1, when=1, typ="dinner"):
        return self.ok(self.admin.post("/api/vorrat/plan", {"vorrat_id": fid, "n": n, "datum": day(when), "typ": typ}))["id"]


class MinutesTest(unittest.TestCase):
    def test_minutes(self):
        for text, n in (("45 min", 45), ("90 min", 90), ("1 h 20 min", 80), ("1 Std. 10 Min.", 70), ("1,5 Stunden", 90), ("½ Stunde", 30),
                        ("20–30 min", 30), ("20 bis 30 Minuten", 30), ("1-2 h", 120), ("0:45", 45), ("25", 25), ("2 hours", 120),
                        ("", None), (None, None), ("über Nacht", None)):
            self.assertEqual(tonight.minutes(text), n, text)


class TodayTest(Base):
    def rounds(self, q=""):
        return self.ok(self.admin.get("/api/heute" + q))["runden"]

    def names(self, q=""):
        return {x["name"]: x["art"] for r in self.rounds(q) for x in r}

    def quick(self, name, stars=5, zeiten=None, **b):
        slug = self.recipe(name, zeiten=zeiten or {"gesamt": "20 min"}, **b)
        if stars:
            self.ok(self.admin.post(f"/api/rezepte/{slug}/sterne", {"sterne": stars}))
        return slug

    def test_today(self):
        self.assertEqual(self.rounds(), [], "an empty household has nothing to suggest")
        only = self.quick("Einziges Gericht")
        self.assertEqual([[x["name"] for x in r] for r in self.rounds()], [["Einziges Gericht"]])

        # one of each kind, in this order
        later = self.freeze("Eintopf spät", 2, haltbar_bis=day(90))
        self.freeze("Eintopf bald", 2, haltbar_bis=day(5))
        self.freeze("Erbsen", 3, kategorie="sonstiges")
        self.freeze("Porridge", 3, kategorie="fruehstueck")
        for z in ("Linsen", "Kokosmilch"):
            self.ok(self.admin.post("/api/schrank", {"name": z}))
        z = lambda *n: [{"menge": 200, "einheit": "g", "name": x} for x in n]  # noqa: E731
        self.recipe("Linsencurry", zutaten=z("Linsen", "Kokosmilch", "Lauch"))
        self.recipe("Kaum was da", zutaten=z("Linsen", "Lachs", "Fenchel", "Dill"))
        first = self.rounds()[0]
        self.assertEqual([(x["art"], x["name"]) for x in first],
                         [("vorrat", "Eintopf bald"), ("schrank", "Linsencurry"), ("schnell", "Einziges Gericht")])
        self.assertEqual((first[0]["frei"], first[1]["fehlt"], first[2]["minuten"]), (2, ["Lauch"], 20))
        got = self.names()
        self.assertNotIn("Erbsen", got)
        self.assertNotIn("Porridge", got)
        self.assertEqual(got["Kaum was da"], "rezept")
        flat = [x["name"] for r in self.rounds() for x in r]
        self.assertEqual(len(flat), len(set(flat)), "nothing twice")
        self.assertEqual({a for a in self.names("?vorrat=0").values()}, {"schnell", "rezept"}, "pantry switched off")

        # reserved portions are not free
        p = self.plan(later, 2, when=20)
        self.assertNotIn("Eintopf spät", self.names())
        self.ok(self.admin.post(f"/api/plan/{p}/weg"))

        # quick: only with stars and a known short time
        self.quick("Langsam", zeiten={"gesamt": "1 h 20 min"})
        self.quick("Nur Kochzeit", zeiten={"kochen": "10 min"})
        self.quick("Drei Sterne", stars=3)
        self.quick("Zusammen kurz", zeiten={"vorbereitung": "10 min", "kochen": "15 min"})
        got = self.names()
        self.assertEqual([got.get(n) for n in ("Langsam", "Nur Kochzeit", "Drei Sterne", "Zusammen kurz")], ["rezept", "rezept", "rezept", "schnell"])

        # breakfast and whole batches are no dinner
        self.quick("Rührei", kategorien=["Frühstück"])
        self.quick("Bananenbrot", ganz=True)
        # „Ei“ is not in „Reis“ or „Fleisch“
        self.quick("Reispfanne", zutaten=z("Reis", "Hackfleisch"))
        self.quick("Eierspeise", zutaten=z("Ei", "Speck"))
        self.ok(self.admin.post("/api/abneigungen", {"zutat": "Ei", "aktion": "add"}))
        got = self.names()
        self.assertIn("Reispfanne", got)
        for n in ("Rührei", "Bananenbrot", "Eierspeise"):
            self.assertNotIn(n, got)

        # eaten yesterday or planned soon: not today; far away does not matter
        for when, there in ((-1, False), (3, False), (20, True)):
            p = self.ok(self.admin.post("/api/plan", {"datum": day(when), "typ": "dinner", "slug": only}))
            self.assertEqual("Einziges Gericht" in self.names(), there, when)
            self.ok(self.admin.post(f"/api/plan/{p['id']}/weg"))
        p = self.ok(self.admin.post("/api/plan", {"datum": day(2), "typ": "dinner", "titel": "Rest: Einziges Gericht"}))
        self.assertNotIn("Einziges Gericht", self.names(), "leftovers count too")
        self.ok(self.admin.post(f"/api/plan/{p['id']}/weg"))
        # the frozen dish of yesterday, also when its recipe could be cooked
        slug = self.quick("Gulasch")
        fid = self.freeze("Gulasch", 4, recipe_slug=slug)
        self.assertEqual(self.names()["Gulasch"], "vorrat", "what is frozen is not cooked fresh")
        self.plan(fid, 1, when=-1)
        self.assertNotIn("Gulasch", self.names())
        self.assertEqual(self.server.client().get("/api/heute").status, 401)


# runs ticks of the reminder against the data of the test server, with a notify that only writes down
TICKS = """import datetime, json, sys
sys.path[0] = {app!r}
import store, notify, thaw
job = json.load(sys.stdin)
out, sent = [], []
def send(text, title="", only=None, view=""):
    if not job["reach"]:
        return {{"sent": [], "errors": {{"ntfy": "x"}}}}
    sent.append([store.household_id(), text, view])
    return {{"sent": ["ntfy"], "errors": job["errors"]}}
notify.send = send
notify.channels = lambda: job["channels"]
with store.in_household(job["hid"]):
    for t in job["at"]:
        out.append(thaw.tick(datetime.datetime.combine(datetime.date.today(), datetime.time.fromisoformat(t))))
json.dump({{"out": out, "sent": sent}}, sys.stdout)
"""


class ThawTest(Base):
    def tick(self, *at, reach=True, errors=None, channels=("ntfy",), hid=1):
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", TICKS.format(app=APP)], capture_output=True, encoding="utf-8", timeout=60,
                           input=json.dumps({"at": at, "reach": reach, "errors": errors or {}, "channels": channels, "hid": hid}),
                           env={**os.environ, **self.server.env})
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout.splitlines()[-1])
        self.assertTrue(all(s[2] == "week" for s in d["sent"]))
        return d["out"]

    def fresh(self):
        """A new evening."""
        import sqlite3
        c = sqlite3.connect(os.path.join(self.server.data, "food-tinder.db"))
        c.execute("DELETE FROM meta WHERE key='auftauen'")
        c.execute("DELETE FROM plan")
        c.execute("DELETE FROM gegessen")
        c.commit()
        c.close()

    def setUp(self):
        self.fresh()

    def test_once_in_the_evening(self):
        slug = self.recipe("Chili", aufwaermen={"gefroren": {"watt": 800, "minuten": 6}})
        fid = self.freeze("Chili", 4, recipe_slug=slug)
        self.plan(fid, 2)
        self.assertEqual(self.tick("18:59"), [None])
        out = self.tick("19:00", "19:01", "20:30")
        self.assertEqual(out, ["Tomorrow from the freezer: Chili (2 servings). Move it to the fridge now.\n"
                               "Or microwave from frozen, per serving: 6:00 min", None, None])
        self.assertEqual(self.tick("19:02"), [None], "nothing twice after a restart")
        self.fresh()
        self.plan(fid, 2)
        self.assertEqual(self.tick("21:01"), [None], "too late")

    def test_planned_after_the_message(self):
        self.assertEqual(self.tick("19:00"), [None])
        self.plan(self.freeze("Suppe spät", 2), 1)
        self.assertEqual(self.tick("19:30"), [None], "the evening was looked at already")

    def test_channels(self):
        self.plan(self.freeze("Suppe Kanal", 2), 1)
        self.assertEqual(self.tick("19:00", channels=()), [None])
        self.assertEqual(self.tick("19:01", reach=False), [None])
        out = self.tick("19:05", "19:12", errors={"telegram": "x"})
        self.assertIsNone(out[0], "waits ten minutes")
        self.assertIn("Suppe Kanal", out[1])
        self.assertEqual(self.tick("19:30"), [None], "one channel is enough")

    def test_what_counts(self):
        gone, eaten, other = self.freeze("Weg", 1), self.freeze("Gegessen", 2), self.freeze("Lasagne", 3)
        self.plan(gone, 1)
        self.ok(self.admin.post(f"/api/vorrat/{gone}", {"anzahl": 0}))
        e = self.plan(eaten, 1)
        self.ok(self.admin.post("/api/gegessen", {"mealplan_id": e}))
        self.plan(other, 1, when=0)
        self.plan(other, 1, when=2)
        self.assertEqual(self.tick("19:00"), [None], "deleted, eaten or another day")
        self.fresh()
        self.plan(other, 1, typ="lunch")
        self.plan(other, 1)
        self.plan(eaten, 1)
        self.assertEqual(self.tick("19:00"), ["Tomorrow from the freezer: Lasagne (2 servings), Gegessen (1 serving). Move them to the fridge now."])

    def test_settings(self):
        m, _ = self.member()
        self.assertEqual(self.ok(m.get("/api/household/thaw")), {"on": True, "time": "19:00", "channels": 0})
        self.assertEqual(self.ok(m.post("/api/household/thaw", {"time": "20:15"}))["time"], "20:15")
        for bad in ("25:00", "8", "", None, 7):
            self.assertEqual(m.post("/api/household/thaw", {"time": bad}).status, 400, bad)
        self.ok(self.admin.post("/api/household", {"description": "zwei Leute"}))
        self.assertEqual(self.ok(m.get("/api/household/thaw"))["time"], "20:15", "saving the household keeps it")
        self.plan(self.freeze("Curry", 2), 1)
        self.assertEqual(self.tick("19:30"), [None])
        self.assertFalse(self.ok(m.post("/api/household/thaw", {"on": False}))["on"])
        self.assertEqual(self.tick("20:15"), [None])
        self.ok(m.post("/api/household/thaw", {"on": True}))
        self.ok(self.admin.post("/api/household", {"language": "de"}))
        self.assertEqual(self.tick("20:16"), ["Morgen aus dem Gefrierschrank: Curry (1 Portion). Leg es jetzt in den Kühlschrank."])
        self.ok(self.admin.post("/api/household", {"language": "en"}))
        self.ok(m.post("/api/household/thaw", {"time": "19:00"}))
        t = self.token()
        self.assertEqual(self.server.client(token=t["token"]).post("/api/household/thaw", {"on": False}).status, 403)

    def test_households_apart(self):
        h = self.ok(self.admin.post("/api/households", {"name": "Zweite", "language": "en"}))
        self.plan(self.freeze("Nur eins", 2), 1)
        self.assertEqual(self.tick("19:00", hid=h["id"]), [None])
        self.assertIn("Nur eins", self.tick("19:00")[0])


if __name__ == "__main__":
    unittest.main()
