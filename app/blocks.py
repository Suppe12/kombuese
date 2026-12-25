"""Frozen blocks (#103): dishes and side dishes frozen in silicone moulds, put together to a meal later.

Per household: the moulds (block_form), the blocks in the freezer (block) with ml and nutrients of ONE block, and plan entries
made of blocks (plan.bloecke). They are kept apart from the freezer portions (table vorrat): the AI runs, the ideas and people
who switched the area off never see them. What of a recipe goes into a mould: blocksplit.py.

A plan entry of blocks is one meal for one person, like the servings of nutrition.planned: {"teile": [{id, name, n, nutrients}],
"frisch": {"beilage", "name", "g", nutrients} | null}. Planning takes nothing out. "Eaten" does, per person, and undoing it
puts back exactly what was taken (gegessen.bloecke)."""
import json
import re
from datetime import date, timedelta

import household
import store
from blocksplit import NW, SIDES, info
from store import Error

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SIDE_NAMES = {"de": {"reis": "Reis", "nudeln": "Nudeln", "pueree": "Kartoffelpüree"},
              "en": {"reis": "Rice", "nudeln": "Pasta", "pueree": "Mashed potatoes"}}
KEEP_DAYS = 90  # best before when nothing is given
MAX_FORMS, MAX_BLOCKS = 12, 200


def init():
    with store.con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS block_form (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ml INTEGER NOT NULL,                 -- one well
              faecher INTEGER NOT NULL,            -- wells of one mould
              anzahl INTEGER NOT NULL              -- how many of this mould
            );
            CREATE TABLE IF NOT EXISTS block (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              rezept_id TEXT,                      -- the recipe it was cooked from
              beilage TEXT NOT NULL DEFAULT '',    -- reis | nudeln | pueree: a side dish; '' = a dish
              n REAL NOT NULL,                     -- blocks left; at 0 the row stays a while, so undoing a meal can fill it again
              ml INTEGER NOT NULL,                 -- one block
              kcal REAL, protein REAL, kh REAL, fett REAL,   -- one block, NULL = not known
              je_essen REAL NOT NULL DEFAULT 1,    -- blocks for one meal, as planned when cooking
              eingefroren TEXT, haltbar_bis TEXT,
              geaendert TEXT
            );
        """)
        for table, col in (("plan", "bloecke"), ("gegessen", "bloecke")):  # JSON: the meal; what was taken out of the freezer
            if col not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
        c.execute("DELETE FROM block WHERE n<=0 AND geaendert < ?", (str(date.today() - timedelta(days=60)),))


def _side(k):
    return SIDE_NAMES[household.language()][k]


def _float(v, lo, hi, what):
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        x = None
    if x is None or not lo <= x <= hi:
        raise Error(f"Ungültiger Wert: {what}")
    return x


def _day(v):
    try:
        return str(date.fromisoformat(v)) if DATE.fullmatch(v or "") else None
    except (TypeError, ValueError):
        return None


# ---------- moulds ----------
def forms(c):
    return [dict(r) for r in c.execute("SELECT * FROM block_form ORDER BY id")]


def save_forms(rows):
    """The whole list of moulds; rows with an id stay the same mould."""
    if not isinstance(rows, list) or len(rows) > MAX_FORMS or not all(isinstance(r, dict) for r in rows):
        raise Error("Ungültige Formen")
    new = [(int(r["id"]) if str(r.get("id") or "").isdigit() else None, round(_float(r.get("ml"), 5, 2000, "ml")),
            round(_float(r.get("faecher"), 1, 60, "faecher")), round(_float(r.get("anzahl", 1), 1, 20, "anzahl"))) for r in rows]
    with store.lock, store.con() as c:
        c.execute("DELETE FROM block_form")
        c.executemany("INSERT INTO block_form(id, ml, faecher, anzahl) VALUES(?,?,?,?)", new)
    return overview()


# ---------- stock ----------
def overview():
    today = str(date.today())
    with store.con() as c:
        rows = [dict(r) for r in c.execute("""SELECT b.*, r.slug, r.name AS rezept, r.bild FROM block b LEFT JOIN rezept r ON r.id = b.rezept_id
                                              WHERE b.n > 0 ORDER BY b.beilage != '', b.name COLLATE NOCASE, b.eingefroren, b.id""")]
        planned = {}
        for p in c.execute("""SELECT bloecke FROM plan WHERE bloecke IS NOT NULL AND datum>=?
                              AND NOT EXISTS (SELECT 1 FROM gegessen g WHERE g.mealplan_id = plan.id)""", (today,)):
            for t in json.loads(p["bloecke"])["teile"]:
                planned[t["id"]] = planned.get(t["id"], 0) + t["n"]
        fs = forms(c)
    return {"formen": fs, "beilagen": {k: {**v, "name": _side(k)} for k, v in SIDES.items()}, "bloecke": [{
        "id": r["id"], "name": r["name"], "slug": r["slug"], "rezept": r["rezept"], "rezept_id": r["rezept_id"], "bild": bool(r["bild"]),
        "beilage": r["beilage"], "n": r["n"], "geplant": round(planned.get(r["id"], 0), 2), "ml": r["ml"], "je_essen": r["je_essen"],
        "eingefroren": r["eingefroren"], "haltbar_bis": r["haltbar_bis"], **{k: r[k] for k in NW}} for r in rows]}


def add(entries):
    """Freshly frozen blocks: [{slug | beilage, n, ml, je_essen, name, haltbar_bis}]. The nutrients come from the recipe's dish
    part or from the side dish, by volume."""
    if not isinstance(entries, list) or not 1 <= len(entries) <= 10 or not all(isinstance(e, dict) for e in entries):
        raise Error("Keine Blöcke angegeben")
    rows = []
    for e in entries:
        n, ml = round(_float(e.get("n"), .5, MAX_BLOCKS, "n"), 2), _float(e.get("ml"), 5, 2000, "ml")
        side = e.get("beilage") if e.get("beilage") in SIDES else ""
        rid = None
        if side:
            s = SIDES[side]
            name, per = _side(side), {k: s[k] / s["ml"] for k in NW}
        else:
            r = store.recipe(str(e.get("slug") or ""))
            d = info(r)
            rid, name = r["id"], d["name"] or r["name"]
            per = {k: d["nw"][k] / d["ml"] for k in NW} if d["nw"] and d["ml"] else None
        name = re.sub(r"\s+", " ", str(e.get("name") or "")).strip()[:80] or name
        rows.append((name, rid, side, n, round(ml), *[round(per[k] * ml, 1) if per else None for k in NW],
                     round(_float(e.get("je_essen", 1), .25, 20, "je_essen"), 2), str(date.today()),
                     _day(e.get("haltbar_bis")) or str(date.today() + timedelta(days=KEEP_DAYS)), store.now()))
    with store.lock, store.con() as c:
        c.executemany("""INSERT INTO block(name, rezept_id, beilage, n, ml, kcal, protein, kh, fett, je_essen, eingefroren, haltbar_bis, geaendert)
                         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    return overview()


def change(bid, b):
    """{delta} or {n, name, haltbar_bis}; 0 = used up or thrown away."""
    with store.lock, store.con() as c:
        r = c.execute("SELECT * FROM block WHERE id=?", (bid,)).fetchone()
        if not r:
            raise Error("Block nicht gefunden")
        n = r["n"] + _float(b["delta"], -MAX_BLOCKS, MAX_BLOCKS, "delta") if "delta" in b else _float(b.get("n", r["n"]), 0, MAX_BLOCKS, "n")
        name = re.sub(r"\s+", " ", str(b.get("name") or "")).strip()[:80] or r["name"]
        c.execute("UPDATE block SET n=?, name=?, haltbar_bis=?, geaendert=? WHERE id=?",
                  (round(min(MAX_BLOCKS, max(0, n)), 2), name, _day(b["haltbar_bis"]) if "haltbar_bis" in b else r["haltbar_bis"], store.now(), bid))
    return overview()


# ---------- meals of blocks ----------
def _count(n):
    n = round(n, 2)
    t = f"{n:g}" if household.language() == "en" else f"{n:g}".replace(".", ",")
    return f"{t} " + (("block" if n <= 1 else "blocks") if household.language() == "en" else ("Block" if n <= 1 else "Blöcke"))


def nutrients(meal):
    """Sum of a meal, None when a part has no figures (a wrong number is worse than none)."""
    parts = [*meal["teile"], *([meal["frisch"]] if meal.get("frisch") else [])]
    if any(p.get("kcal") is None for p in parts):
        return None
    return {k: round(sum((p.get(k) or 0) * (p["n"] if "n" in p else 1) for p in parts), 1) for k in NW}


def plan(day, meal_type, parts, fresh=None):
    """A meal from the freezer into the week plan: parts [{id, n}], fresh {beilage, g} = a side dish cooked fresh with it."""
    if not isinstance(parts, list) or not 1 <= len(parts) <= 6 or not all(isinstance(p, dict) for p in parts):
        raise Error("Keine Blöcke angegeben")
    if not _day(day):
        raise Error("Datum fehlt")
    out = []
    with store.con() as c:
        for p in parts:
            r = c.execute("SELECT * FROM block WHERE id=? AND n>0", (int(_float(p.get("id"), 1, 1e12, "id")),)).fetchone()
            if not r:
                raise Error("Block nicht gefunden")
            n = round(_float(p.get("n", 1), .25, 20, "n"), 2)
            if n > r["n"]:
                raise Error("So viele Blöcke sind nicht mehr da")
            out.append({"id": r["id"], "name": r["name"], "n": n, "ml": r["ml"], **{k: r[k] for k in NW}})
    meal = {"teile": out, "frisch": None}
    if isinstance(fresh, dict) and fresh.get("beilage") in SIDES:
        g, s = _float(fresh.get("g"), 5, 1000, "g"), SIDES[fresh["beilage"]]
        meal["frisch"] = {"beilage": fresh["beilage"], "name": _side(fresh["beilage"]), "g": round(g), **{k: round(s[k] * g, 1) for k in NW}}
    en = household.language() == "en"
    names = [p["name"] for p in out] + ([meal["frisch"]["name"]] if meal["frisch"] else [])
    title = names[0] + ((" with " if en else " mit ") + (" and " if en else " und ").join(names[1:]) if names[1:] else "")
    text = ("From the freezer: " if en else "Aus dem Gefrierschrank: ") + ", ".join(f"{_count(p['n'])} {p['name']}" for p in out)
    if meal["frisch"]:
        text += (". Cook fresh: " if en else ". Frisch dazu: ") + f"{meal['frisch']['g']} g {meal['frisch']['name']}"
    eid = store.add_plan_entry(day, meal_type, None, title, text)
    with store.lock, store.con() as c:
        c.execute("UPDATE plan SET bloecke=? WHERE id=?", (json.dumps(meal, ensure_ascii=False), eid))
    return {"ok": True, "id": eid, "datum": day, "titel": title}


def recipe_of(meal):
    """The recipe of the first dish block (for reheating), None if it is gone."""
    with store.con() as c:
        for p in meal["teile"]:
            r = c.execute("SELECT rezept_id FROM block WHERE id=?", (p["id"],)).fetchone()
            if r and r["rezept_id"]:
                try:
                    return store.recipe(r["rezept_id"])
                except Error:
                    return None
    return None


def take(c, meal, meals):
    """Eaten: takes the blocks of `meals` meals out → what was really there [[id, n], …] (for undoing)."""
    out = []
    for p in meal["teile"]:
        r = c.execute("SELECT n FROM block WHERE id=?", (p["id"],)).fetchone()
        n = min(r["n"], round(p["n"] * meals, 2)) if r else 0
        if n > 0:
            c.execute("UPDATE block SET n=round(n-?, 2), geaendert=? WHERE id=?", (n, store.now(), p["id"]))
            out.append([p["id"], n])
    return out


def put_back(c, taken):
    for bid, n in taken or []:
        c.execute("UPDATE block SET n=round(n+?, 2), geaendert=? WHERE id=?", (n, store.now(), bid))
