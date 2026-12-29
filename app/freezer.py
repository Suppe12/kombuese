"""Freezer of Kombüse (table vorrat): portions, their place in the week plan and what is taken out when they are eaten (#110).

A plan entry from the freezer has no recipe of its own but a link (plan.vorrat, JSON):
{"id": freezer entry, "n": amount planned for everybody together, "name", "einheit", "slug", "vorher": {…}}. Without a recipe
it is neither on the shopping list nor cooked, so nothing is booked out of the cupboard. „vorher“ is the entry as it was before
somebody linked it, for taking the link off again.
Planning takes nothing out, it reserves: „geplant“ and „frei“ are counted from the plan every time. Eating takes out
(gegessen.vorrat, JSON: what was taken and the row, so undoing works after the last portion too).
Frozen blocks are kept apart (blocks.py)."""
import json
import re
from datetime import date

import household
import households
import store
from store import Error

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
COLUMNS = ("id", "name", "anzahl", "einheit", "kategorie", "eingefroren", "haltbar_bis", "notiz", "recipe_slug", "geaendert")
UNITS_EN = {"Portion": ("serving", "servings"), "Stück": ("piece", "pieces"), "Box": ("box", "boxes"), "Beutel": ("bag", "bags")}
UNITS_DE = {"Portion": ("Portion", "Portionen"), "Stück": ("Stück", "Stück"), "Box": ("Box", "Boxen"), "Beutel": ("Beutel", "Beutel")}


def init():
    """After store.init and nutrition.init: both tables get the column."""
    with store.lock, store.con() as c:
        for table in ("plan", "gegessen"):
            if "vorrat" not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:
                c.execute(f"ALTER TABLE {table} ADD COLUMN vorrat TEXT")


# ---------- stock ----------
def _planned(c, skip=None):
    """{freezer id: reserved from today on}. Eaten counts as taken; when everybody ate, the rest is free again."""
    out, members = {}, set(households.member_ids())
    for p in c.execute("SELECT id, vorrat FROM plan WHERE vorrat IS NOT NULL AND datum>=?", (str(date.today()),)).fetchall():
        if p["id"] == skip:
            continue
        eaten = c.execute("SELECT user_id, vorrat FROM gegessen WHERE mealplan_id=?", (p["id"],)).fetchall()
        if eaten and not members - {r["user_id"] for r in eaten}:
            continue
        link = json.loads(p["vorrat"])
        rest = link["n"] - sum(json.loads(r["vorrat"])["n"] for r in eaten if r["vorrat"])
        if rest > 0:
            out[link["id"]] = round(out.get(link["id"], 0) + rest, 2)
    return out


def overview(c):
    planned = _planned(c)
    out = []
    for r in c.execute("SELECT * FROM vorrat WHERE anzahl > 0 ORDER BY CASE WHEN haltbar_bis IS NULL OR haltbar_bis='' THEN 1 ELSE 0 END, haltbar_bis, name"):
        n = planned.get(r["id"], 0)
        out.append({**dict(r), "geplant": n, "frei": max(0, round(r["anzahl"] - n, 2))})
    return out


def _amount(v):
    try:
        x = round(float(str(v).replace(",", ".")), 2)
    except (TypeError, ValueError):
        x = 0
    if not 0 < x <= 100:  # NaN fails too
        raise Error("Ungültige Menge")
    return x


def _row(c, fid):
    try:
        fid = int(fid)
    except (TypeError, ValueError):
        fid = 0
    r = c.execute("SELECT * FROM vorrat WHERE id=? AND anzahl>0", (fid,)).fetchone()
    if not r:
        raise Error("Nicht mehr im Gefrierschrank")
    return r


def exists(fid):
    with store.con() as c:
        return _row(c, fid)["id"]


def _link(c, fid, n, day, eat_now=False, skip=None):
    """Checks the amount. Reserved portions may be eaten now, but not planned twice; a day that is over reserves nothing."""
    r, n = _row(c, fid), _amount(n)
    there = r["anzahl"] if eat_now or day < str(date.today()) else r["anzahl"] - _planned(c, skip).get(r["id"], 0)
    if n > round(there, 2) + 0.001:
        raise Error("So viele Portionen sind nicht mehr frei")
    return {"id": r["id"], "n": n, "name": r["name"], "einheit": r["einheit"], "slug": r["recipe_slug"] or ""}


def amount_text(link, en):
    """„2 Portionen“ for {n, einheit}."""
    u = (UNITS_EN if en else UNITS_DE).get(link["einheit"], (link["einheit"],) * 2)[0 if link["n"] <= 1 else 1]
    n = f"{link['n']:g}" if en else f"{link['n']:g}".replace(".", ",")
    return f"{n} {u}".strip()


def _text(link):
    en = household.language() == "en"
    return ("From the freezer: " if en else "Aus dem Gefrierschrank: ") + amount_text(link, en)


# ---------- week plan ----------
def plan(fid, n, day, meal_type, text="", eat_now=False):
    """A meal from the freezer into the week plan."""
    if not DATE.fullmatch(str(day or "")):
        raise Error("Datum fehlt")
    if meal_type not in store.MEAL_TYPES:
        meal_type = "dinner"
    with store.lock, store.con() as c:
        c.execute("BEGIN IMMEDIATE")  # what is free must not change between the check and the entry
        link = _link(c, fid, n, day, eat_now)
        eid = c.execute("INSERT INTO plan(datum, typ, titel, text, vorrat) VALUES(?,?,?,?,?)",
                        (day, meal_type, link["name"], str(text or "")[:1000] or _text(link), json.dumps(link, ensure_ascii=False))).lastrowid
    return {"ok": True, "id": eid, "datum": day, "titel": link["name"]}


def _open_entry(c, eid):
    e = c.execute("SELECT * FROM plan WHERE id=?", (eid,)).fetchone()
    if not e:
        raise Error("Plan-Eintrag nicht gefunden")
    if c.execute("SELECT 1 FROM gegessen WHERE mealplan_id=?", (eid,)).fetchone():
        raise Error("Schon gegessen, bitte erst rückgängig machen")
    return e


def _on_list(c, name):
    """Are ingredients of this recipe still to buy? The list belongs to the user, linking an entry does not change it."""
    return any(t.get("r") == name for r in c.execute("SELECT roh FROM einkauf WHERE checked=0 AND roh IS NOT NULL")
               for t in json.loads(r["roh"])["teile"])


def link_entry(eid, fid, n):
    """An entry that is there already comes from the freezer now, or another amount of it."""
    with store.lock, store.con() as c:
        c.execute("BEGIN IMMEDIATE")
        e = _open_entry(c, eid)
        if e["bloecke"]:
            raise Error("Der Eintrag besteht schon aus Blöcken")
        old = json.loads(e["vorrat"]) if e["vorrat"] else None
        link = _link(c, fid, n, e["datum"], skip=eid)
        before = {k: e[k] for k in ("rezept_id", "scale", "titel", "text")} if not old else old.get("vorher")
        if before:
            link["vorher"] = before
        own = e["text"] and not (old and e["text"] == _text(old))  # a text somebody wrote stays
        c.execute("UPDATE plan SET rezept_id=NULL, scale=NULL, titel=?, text=?, vorrat=? WHERE id=?",
                  (link["name"], e["text"] if own else _text(link), json.dumps(link, ensure_ascii=False), eid))
        r = c.execute("SELECT name FROM rezept WHERE id=?", (e["rezept_id"],)).fetchone() if e["rezept_id"] else None
        listed = bool(r) and _on_list(c, r["name"])
    return {"ok": True, "id": eid, "titel": link["name"], "liste": listed}


def unlink_entry(eid):
    """Not from the freezer after all: the entry as it was, otherwise the recipe cooked fresh, otherwise only the name."""
    with store.con() as c:
        e = _open_entry(c, eid)
    if not e["vorrat"]:
        return {"ok": True, "id": eid, "titel": e["titel"]}
    link = json.loads(e["vorrat"])
    new, r = {"rezept_id": None, "scale": None, "titel": link["name"], "text": "" if e["text"] == _text(link) else e["text"]}, recipe_of(link)
    with store.lock, store.con() as c:
        before = link.get("vorher")
        if before and (not before["rezept_id"] or c.execute("SELECT 1 FROM rezept WHERE id=?", (before["rezept_id"],)).fetchone()):
            new = before
        elif r:
            new.update(rezept_id=r["id"], titel="", scale=round(store.whole(link["n"] / float(r["portionen"] or 1), r.get("ganz")), 3))
        c.execute("UPDATE plan SET rezept_id=?, scale=?, titel=?, text=?, vorrat=NULL WHERE id=?",
                  (new["rezept_id"], new["scale"], new["titel"], new["text"], eid))
        q = c.execute("SELECT name FROM rezept WHERE id=?", (new["rezept_id"],)).fetchone() if new["rezept_id"] else None
        listed = _on_list(c, q["name"]) if q else None  # None: nothing to cook, nothing to buy
    return {"ok": True, "id": eid, "titel": new["titel"] or (r or {}).get("name") or link["name"], "liste": listed}


def recipe_of(link):
    """The recipe behind a freezer entry (nutrients, reheating): by its slug, otherwise by exactly the same name, or None."""
    try:
        if link.get("slug"):
            return store.recipe(link["slug"])
    except Error:
        pass
    with store.con() as c:
        r = c.execute("SELECT slug FROM rezept WHERE name=? COLLATE NOCASE", (link["name"],)).fetchone()
    return store.recipe(r["slug"]) if r else None


# ---------- eating ----------
def take(c, fid, n):
    """Takes out what is there, at most n → what to remember for undoing, or None."""
    r = c.execute("SELECT * FROM vorrat WHERE id=?", (fid,)).fetchone()
    n = round(min(r["anzahl"], n), 2) if r else 0
    if n <= 0:
        return None
    c.execute("UPDATE vorrat SET anzahl=round(anzahl-?, 2), geaendert=? WHERE id=?", (n, store.now(), fid))
    c.execute("DELETE FROM vorrat WHERE id=? AND anzahl<=0", (fid,))
    return {"id": fid, "n": n, "zeile": {k: r[k] for k in COLUMNS}}


def put_back(c, taken):
    """Undo: into the row, or the row again under its old id when it was used up meanwhile."""
    if not taken:
        return
    if c.execute("UPDATE vorrat SET anzahl=round(anzahl+?, 2), geaendert=? WHERE id=?", (taken["n"], store.now(), taken["id"])).rowcount:
        return
    row = {**taken["zeile"], "anzahl": taken["n"], "geaendert": store.now()}
    c.execute(f"INSERT INTO vorrat({','.join(COLUMNS)}) VALUES({','.join('?' * len(COLUMNS))})", [row[k] for k in COLUMNS])


# ---------- the AI's week plan ----------
def check_proposal(entries):
    """What is wrong with the freezer entries of a proposal (text for the AI), or None. Fills in name, unit and slug."""
    with store.con() as c:
        rows = {r["id"]: r for r in overview(c)}
    used = {}
    for e in entries:
        link = e.get("vorrat")
        if not link:
            continue
        r = rows.get(link["id"])
        if not r:
            return f"vorrat_id {link['id']} ({e['datum']}) is not in the freezer: take an id from GET /api/vorrat."
        used[r["id"]] = round(used.get(r["id"], 0) + link["n"], 2)
        if used[r["id"]] > r["frei"]:
            return (f"{r['name']} (vorrat_id {r['id']}): the proposal uses {used[r['id']]:g}, but only {r['frei']:g} are free (field frei). "
                    f"portionen is the amount for everybody together.")
        link.update(name=r["name"], einheit=r["einheit"])
        e["titel"] = e["titel"] or r["name"]
    return None


def scale_proposal(entries, people):
    """Another number of people: every freezer entry in the same amount per person, as far as the stock goes."""
    with store.con() as c:
        free = {r["id"]: r["frei"] for r in overview(c)}
    for e in entries:
        link = e.get("vorrat")
        if link:
            want = round(link["je"] * people, 2)
            link["n"] = round(max(0, min(want, free.get(link["id"], 0))), 2)
            link["fehlt"] = round(want - link["n"], 2)
            free[link["id"]] = free.get(link["id"], 0) - link["n"]
