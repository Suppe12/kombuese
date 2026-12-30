"""Best before in the pantry (#113): dates per pack, what runs out, the reminder in advance."""
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from harness import ServerTestCase  # noqa: E402

APP = os.path.dirname(harness.SERVER)


def day(n):
    return str(datetime.date.today() + datetime.timedelta(days=n))


class Base(ServerTestCase):
    def rows(self):
        return {r["name"]: r for r in self.ok(self.admin.get("/api/schrank"))["schrank"]}

    def packs(self, name):
        return [(p["haltbar_bis"], p["menge"]) for p in self.rows()[name]["chargen"]]

    def add(self, name, n=None, unit="g", until=None):
        return self.ok(self.admin.post("/api/schrank", {"name": name, "menge": n, "einheit": unit, "haltbar_bis": until}))["buchung"]

    def edit(self, name, **b):
        return self.admin.post(f"/api/schrank/{self.rows()[name]['id']}", b)

    def undo(self, bid):
        self.ok(self.admin.post("/api/schrank/rueckgaengig", {"buchung": bid}))


class PacksTest(Base):
    def test_dates(self):
        self.add("Linsen", 500, until="2027-02")
        self.assertEqual(self.packs("Linsen"), [("2027-02-28", 500)], "a month is its last day")
        self.add("Mais", 1, "Dose", until="2028-12")
        self.assertEqual(self.rows()["Mais"]["haltbar_bis"], "2028-12-31")
        for bad in ("2027-02-30", "2027-13", "morgen", "1999-01-01", "0327", 7):
            self.assertEqual(self.admin.post("/api/schrank", {"name": "Falsch", "haltbar_bis": bad}).status, 400, bad)
            self.assertEqual(self.edit("Mais", haltbar_bis=bad).status, 400, bad)
        self.assertNotIn("Falsch", self.rows())
        for bad in ("x", [1], [{"haltbar_bis": "2027-01-01", "menge": "viel"}], [{"haltbar_bis": "2027-01-01", "menge": [1]}]):
            self.assertEqual(self.edit("Mais", chargen=bad).status, 400, bad)
        self.assertEqual(self.admin.post("/api/schrank/99999", {"haltbar_bis": "2027-01-01"}).status, 400)

    def test_oldest_first(self):
        self.ok(self.admin.post("/api/zutaten", {"name": "Reis", "kategorie": "Getreide"}))
        self.add("Reis", 1, "kg", "2027-03-31")
        self.add("Reis", 500, "g", "2026-12-31")
        self.assertEqual(self.packs("Reis"), [("2026-12-31", .5), ("2027-03-31", 1)], "in the unit of the row")
        self.add("Reis", 500, "g")
        self.assertEqual(self.packs("Reis"), [("2026-12-31", .5), ("2027-03-31", 1), (None, .5)], "bought without a date")
        slug = self.recipe("Reispfanne", portionen=2, zutaten_text="300 g Reis")
        cook = lambda n: self.ok(self.admin.post("/api/schrank/kochen", {"slug": slug, "zutaten": [{"name": "Reis", "menge": 300, "einheit": "g"}], "nr": n}))["schrank"]["buchung"]  # noqa: E731
        cook("a")
        self.assertEqual(self.packs("Reis")[0], ("2026-12-31", .2))
        b = cook("b")
        self.assertEqual(self.packs("Reis"), [("2027-03-31", .9), (None, .5)], "the old pack is used up, the next date counts")
        self.undo(b)
        self.assertEqual(self.packs("Reis"), [("2026-12-31", .2), ("2027-03-31", 1), (None, .5)])
        b = cook("c")
        self.ok(self.edit("Reis", chargen=[{"haltbar_bis": "2029-01-01", "menge": .9}]))
        self.undo(b)
        self.assertEqual(self.packs("Reis")[0], ("2029-01-01", .9), "a date set since then survives the undo")
        self.assertAlmostEqual(self.rows()["Reis"]["menge"], 1.7)
        gone = self.ok(self.edit("Reis", leer=True))["buchung"]
        self.assertNotIn("Reis", self.rows())
        self.undo(gone)
        self.assertEqual(self.rows()["Reis"]["haltbar_bis"], "2029-01-01")

    def test_edit(self):
        self.add("Nudeln", 500, until="2027-05-31")
        self.ok(self.edit("Nudeln", haltbar_bis="2027-06-30"))
        self.assertEqual((self.rows()["Nudeln"]["menge"], self.packs("Nudeln")), (500, [("2027-06-30", 500)]), "a date alone leaves the amount")
        self.ok(self.edit("Nudeln", notiz="Vollkorn"))
        self.assertEqual((self.rows()["Nudeln"]["notiz"], self.rows()["Nudeln"]["menge"], self.rows()["Nudeln"]["haltbar_bis"]), ("Vollkorn", 500, "2027-06-30"))
        self.ok(self.edit("Nudeln", menge=800, haltbar_bis="2027-06-30"))
        self.assertEqual(self.packs("Nudeln"), [("2027-06-30", 800)], "one date for everything")
        self.ok(self.edit("Nudeln", menge=300))
        self.assertEqual(self.packs("Nudeln"), [("2027-06-30", 300)])
        self.ok(self.edit("Nudeln", chargen=[{"haltbar_bis": "2027-01-01", "menge": 200}, {"haltbar_bis": "2028-01-01", "menge": 200}]))
        self.assertEqual(self.packs("Nudeln"), [("2027-01-01", 100), ("2028-01-01", 200)], "never more than there is")
        self.ok(self.edit("Nudeln", menge=3, einheit="Packung"))
        self.assertEqual(self.packs("Nudeln"), [("2027-01-01", 1), ("2028-01-01", 2)], "other unit, same packs")
        b = self.ok(self.edit("Nudeln", menge=1, chargen=[{"haltbar_bis": "2027-01-01", "menge": 1}]))["buchung"]
        self.assertEqual(self.packs("Nudeln"), [("2027-01-01", 1)], "the later pack is used up")
        self.undo(b)
        self.assertEqual(self.packs("Nudeln"), [("2027-01-01", 1), ("2028-01-01", 2)], "undo brings its date back, too")
        self.ok(self.edit("Nudeln", haltbar_bis=""))
        self.assertEqual(self.packs("Nudeln"), [(None, 3)])

    def test_amount_unknown(self):
        self.add("Zimt", None, "")
        self.assertEqual(self.packs("Zimt"), [(None, None)])
        b = self.add("Zimt", None, "", "2027-04-30")
        self.assertEqual((self.rows()["Zimt"]["menge"], self.packs("Zimt")), (None, [("2027-04-30", None)]))
        self.undo(b)
        self.assertIsNone(self.rows()["Zimt"]["haltbar_bis"])
        self.add("Zimt", None, "", "2027-04-30")
        self.add("Zimt", 40, "", "2028-04-30")
        self.assertEqual(self.packs("Zimt"), [("2028-04-30", 40)])

    def test_scan(self):
        scan = lambda n, unit, what="rein", **b: self.ok(self.admin.post("/api/barcode", {"code": "4000417025005", "zutat": "Chiasamen", "menge": n, "einheit": unit, "aktion": what, **b}))  # noqa: E731
        scan(None, "Packung", haltbar_bis="2027-01")
        scan(None, "Packung", haltbar_bis="2027-09-15")
        self.assertEqual(self.packs("Chiasamen"), [("2027-01-31", 1), ("2027-09-15", 1)])
        b = scan(250, "g", haltbar_bis="2028-02-01")["buchung"]
        self.assertEqual(self.packs("Chiasamen"), [("2027-01-31", 250), ("2027-09-15", 250), ("2028-02-01", 250)], "packs become grams and keep their dates")
        scan(250, "g", "leer")
        self.assertEqual(self.rows()["Chiasamen"]["haltbar_bis"], "2027-09-15", "the empty pack was the oldest")
        self.assertIsInstance(b, int)
        self.assertEqual(self.admin.post("/api/barcode", {"code": "4000417025005", "zutat": "Chiasamen", "aktion": "rein", "haltbar_bis": "x"}).status, 400)

    def test_soon(self):
        self.ok(self.admin.post("/api/zutaten", {"name": "Kokosmilch", "kategorie": "Konserven"}))
        self.add("Kokosmilch", 2, "Dose", day(10))
        self.add("Uralte Bohnen", 1, "Dose", day(-900))
        self.add("Ewig", 1, "Dose", day(400))
        self.ok(self.admin.post("/api/vorrat", {"name": "Suppe", "anzahl": 2, "haltbar_bis": day(3)}))
        self.ok(self.admin.post("/api/bloecke", {"eintraege": [{"beilage": "reis", "n": 4, "ml": 225, "name": "Reisblock", "haltbar_bis": day(5)}]}))
        d = self.ok(self.admin.get("/api/haltbarkeit"))
        self.assertEqual((d["tage"], [(x["quelle"], x["name"], x["tage"]) for x in d["posten"] if x["name"] in ("Kokosmilch", "Uralte Bohnen", "Ewig", "Suppe", "Reisblock")]),
                         (14, [("schrank", "Uralte Bohnen", -900), ("vorrat", "Suppe", 3), ("block", "Reisblock", 5), ("schrank", "Kokosmilch", 10)]))
        self.recipe("Kokossuppe", zutaten_text="1 Dose Kokosmilch")
        soon = {x["name"] for x in self.ok(self.admin.get("/api/schrank/rezepte"))["bald"]}
        self.assertTrue({"Kokosmilch", "Suppe"} <= soon)
        self.assertNotIn("Uralte Bohnen", soon, "nothing to cook with")

    def test_old_database(self):
        """A database from before: the column appears, old bookings can still be undone."""
        self.add("Honig", 1, "Glas")
        c = sqlite3.connect(os.path.join(self.server.data, "food-tinder.db"))
        bid, log = c.execute("SELECT id, aenderungen FROM schrank_buchung ORDER BY id DESC").fetchone()
        old = json.loads(log)
        row = old[0]["neu"]
        row.pop("mhd")
        c.execute("UPDATE schrank_buchung SET aenderungen=? WHERE id=?", (json.dumps([{"alt": {**row, "menge": 3}, "neu": row}]), bid))
        c.commit()
        c.close()
        self.ok(self.edit("Honig", haltbar_bis="2030-01-01"))
        self.undo(bid)
        self.assertEqual((self.rows()["Honig"]["menge"], self.rows()["Honig"]["haltbar_bis"]), (3, "2030-01-01"))


# ticks against the data of the test server, with a notify that only writes down; at: [days from today, time]
TICKS = """import datetime, json, sys
sys.path[0] = {app!r}
import store, notify, expiry
job = json.load(sys.stdin)
out, views = [], set()
def send(text, title="", only=None, view=""):
    if not job["reach"]:
        return {{"sent": [], "errors": {{"ntfy": "x"}}}}
    views.add(view)
    return {{"sent": ["ntfy"], "errors": {{}}}}
notify.send = send
notify.channels = lambda: job["channels"]
with store.in_household(job["hid"]):
    for n, t in job["at"]:
        out.append(expiry.tick(datetime.datetime.combine(datetime.date.today() + datetime.timedelta(days=n), datetime.time.fromisoformat(t))))
json.dump({{"out": out, "views": sorted(views)}}, sys.stdout)
"""


class ReminderTest(Base):
    def setUp(self):
        c = sqlite3.connect(os.path.join(self.server.data, "food-tinder.db"))
        for q in ("DELETE FROM meta WHERE key='haltbarkeit'", "DELETE FROM schrank", "DELETE FROM vorrat"):
            c.execute(q)
        c.commit()
        c.close()

    def tick(self, *at, reach=True, channels=("ntfy",), hid=1):
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", TICKS.format(app=APP)], capture_output=True, encoding="utf-8", timeout=60,
                           input=json.dumps({"at": at, "reach": reach, "channels": channels, "hid": hid}), env={**os.environ, **self.server.env})
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout.splitlines()[-1])
        self.assertIn(d["views"], ([], ["home"]))
        return [x and re.findall(r"([^,:(]+?) \(", x) for x in d["out"]] if at else d

    def test_once_per_pack(self):
        self.add("Linsen", 500, until=day(16))
        self.add("Alt", 1, "Dose", day(-3))
        self.add("Heute", 1, "Dose", day(0))
        self.assertEqual(self.tick([0, "09:59"], [0, "10:00"], [0, "10:01"], [1, "10:00"], [2, "10:00"], [3, "10:00"]),
                         [None, [" Heute"], None, None, [" Linsen"], None], "14 days before, once")
        self.assertEqual(self.tick([4, "10:00"]), [None], "not after a restart either")
        self.ok(self.edit("Linsen", haltbar_bis=day(17)))
        self.assertEqual(self.tick([5, "12:30"], [6, "11:59"]), [None, [" Linsen"]], "another date is reported again, a missed day made up for")

    def test_unreachable(self):
        self.add("Mais", 1, "Dose", day(5))
        self.assertEqual(self.tick([0, "10:00"], channels=()), [None])
        self.assertEqual(self.tick([0, "10:01"], reach=False), [None])
        self.assertEqual(self.tick([0, "10:05"], [0, "10:12"]), [None, [" Mais"]], "tries again after ten minutes")

    def test_settings(self):
        m, _ = self.member()
        get = lambda: self.ok(m.get("/api/household/expiry"))  # noqa: E731
        self.assertEqual(get(), {"on": True, "days": 14, "time": "10:00", "channels": 0, "ask": True, "check": {"kuehl": 7, "schrank": 90, "tk": 90}})
        for bad in ({"days": -1}, {"days": 366}, {"days": "7"}, {"days": True}, {"days": None}, {"time": "25:00"}):
            self.assertEqual(m.post("/api/household/expiry", bad).status, 400, bad)
        self.ok(m.post("/api/household/expiry", {"days": 30, "time": "18:00"}))
        self.ok(self.admin.post("/api/household", {"description": "zwei Leute"}))
        self.ok(m.post("/api/household/thaw", {"time": "20:00"}))
        self.assertEqual((get()["days"], get()["time"]), (30, "18:00"), "saving the household keeps it")
        self.add("Reis", 1, "kg", day(28))
        self.assertEqual(self.ok(m.get("/api/haltbarkeit"))["posten"][0]["tage"], 28)
        self.assertEqual(self.tick([0, "10:00"], [0, "18:00"]), [None, [" Reis"]])
        self.setUp()
        self.add("Reis", 1, "kg", day(28))
        self.assertFalse(self.ok(m.post("/api/household/expiry", {"on": False}))["on"])
        self.assertEqual(self.tick([0, "18:00"]), [None])
        self.ok(m.post("/api/household/expiry", {"on": True, "days": 14, "time": "10:00"}))
        self.assertEqual(self.server.client(token=self.token()["token"]).post("/api/household/expiry", {"on": False}).status, 403)

    def test_text(self):
        code = ("import sys, datetime; sys.path[0] = sys.argv[1]\nimport household, expiry\nT = datetime.date(2026, 12, 29)\n"
                "x = lambda n, q, d, o='tk': {'name': n, 'quelle': q, 'haltbar_bis': d, 'ort': o, 'ca': o == 'kuehl'}\n"
                "l = [x('Linsen', 'schrank', '2027-01-12', 'schrank'), x('Chili', 'vorrat', '2026-12-31'), x('Reis', 'block', '2027-09-30')]\n"
                "for lang in ('de', 'en'):\n    household.language = lambda: lang\n    print(expiry.text(l, T)); print(expiry.text([l[0]] * 12, T)[-25 - (lang == 'en'):])\n    print(expiry.text([x('Hack', 'schrank', '2026-12-30', 'kuehl')], T))")
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", code, APP], capture_output=True, encoding="utf-8", timeout=60, env={**os.environ, **self.server.env})
        self.assertEqual(r.stdout.splitlines(), [
            "Läuft bald ab: Linsen (bis 12.1.), Chili (Gefrierschrank, bis 31.12.), Reis (Blöcke, bis 30.9.2027).", "bis 12.1.) und 2 weitere.",
            "Läuft bald ab: Hack (Kühlschrank, bis ca. 30.12.).",
            "Use up soon: Linsen (until 12 Jan), Chili (freezer, until 31 Dec), Reis (blocks, until 30 Sep 2027).", "(until 12 Jan) and 2 more.",
            "Use up soon: Hack (fridge, until ca. 30 Dec)."], r.stderr)

    def test_households_apart(self):
        h = self.ok(self.admin.post("/api/households", {"name": "Zweite", "language": "en"}))
        self.add("Nur eins", 1, "Dose", day(1))
        self.assertEqual(self.tick([0, "10:00"], hid=h["id"]), [None])
        self.assertEqual(self.tick([0, "10:00"]), [[" Nur eins"]])


@unittest.skipUnless(shutil.which("node"), "needs node")
class TypedDateTest(unittest.TestCase):
    def test_parse(self):
        with open(os.path.join(APP, "static", "index.html"), encoding="utf-8") as f:
            html = f.read()
        js = re.search(r"^function mhdParse.*?^}", html, re.M | re.S)[0] + "\n" + re.search(r"^const isoD = .*$", html, re.M)[0]
        y = datetime.date.today().year
        md = lambda m, d: str(min(x for x in (datetime.date(y, m, d), datetime.date(y + 1, m, d)) if x >= datetime.date.today()))  # noqa: E731
        want = {"": "", "0327": "2027-03-31", "327": "2027-03-31", "0228": "2028-02-29", "03/27": "2027-03-31", "03.2027": "2027-03-31", "032027": "2027-03-31",
                "150327": "2027-03-15", "15032027": "2027-03-15", "15.3.27": "2027-03-15", "15.03.2027": "2027-03-15", "15/03/2027": "2027-03-15",
                "3/15/27": "2027-03-15", "2027-03-15": "2027-03-15", "20270315": "2027-03-15", "20122027": "2027-12-20", "2023-06": "2023-06-30", "0623": "2023-06-30",
                "15.3.": md(3, 15), "1327": None, "310227": None, "abc": None, "12345678": None, "1": None, "00.03.27": None}
        r = subprocess.run(["node", "-e", js + f"\nconsole.log(JSON.stringify({json.dumps(list(want))}.map(mhdParse)))"], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(dict(zip(want, json.loads(r.stdout or "[]"))), want, r.stderr)


if __name__ == "__main__":
    unittest.main()
