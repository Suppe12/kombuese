"""Pantry (Schrank): shelf-stable stock with amounts, next to the freezer (table vorrat in server.py).

- Bought: what the app sends to Bring is remembered (table unterwegs). Once it shows up in Bring under
  „recently bought“ (checked off in the shop), the amount is booked into the pantry, but only for shelf-stable ingredients.
- Shopping list: store.py weighs the pantry against the need; what is covered shows as „im Schrank“ on the list.
- Cooking: „Fertig“ in cooking mode, „Gegessen“ on a cooking day and „Mealprep fertig“ subtract the recipe amounts,
  only once per plan entry (key plan:<id>). Every booking (table schrank_buchung) can be undone.
- Barcode: Open Food Facts gives name, brand and pack size; the app remembers which ingredient a code belongs to.
- Best before (#113): schrank.mhd holds the dates of the packs in a row, [[YYYY-MM-DD, amount in the unit of the row], …], the
  earliest first; what is left over has no date. Using something up takes from the earliest pack. Outwards: haltbar_bis
  (the earliest) and chargen (all packs). What runs out is collected in expiry.py.
Amounts are kept in the base of the ingredient: grams, millilitres or piece/pack/can …
Table and column names are German and stay (schrank, unterwegs, schrank_buchung, barcode)."""
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

import household
import store
from store import Error

# shelf-stable = goes into the pantry. Fresh produce, meat, dairy and frozen food do not.
SHELF_STABLE_CATEGORIES = {"Gewürze", "Würzmittel & Saucen", "Getreide", "Konserven", "Backzutaten", "Snacks", "Alkohol",
                      "Süßigkeiten", "Öle", "Getränke"}
SHELF_STABLE_NAMES = {"zwiebel", "rote zwiebel", "knoblauch", "kartoffel", "süßkartoffel", "ingwerwurzel"}
_SPOON_UNITS = {"EL", "TL", "Prise", "Messerspitze", "Schuss", "Spritzer"}
_lock = threading.Lock()
_last_checked = store.PerHousehold()  # last Bring check, per household


def init():
    with store.con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS schrank (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              menge REAL,                          -- in einheit; NULL = there, amount unknown
              einheit TEXT NOT NULL DEFAULT '',    -- g, ml, Stück, Packung, Dose …
              kategorie TEXT NOT NULL DEFAULT 'Sonstiges',
              notiz TEXT NOT NULL DEFAULT '',
              geaendert TEXT
            );
            -- sent to Bring, not seen as bought yet
            CREATE TABLE IF NOT EXISTS unterwegs (
              id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, menge REAL, einheit TEXT NOT NULL DEFAULT '', gesendet TEXT NOT NULL
            );
            -- every change to the pantry, for undo. aenderungen: [{id, name, einheit, kategorie, alt, neu}]
            CREATE TABLE IF NOT EXISTS schrank_buchung (
              id INTEGER PRIMARY KEY AUTOINCREMENT, art TEXT NOT NULL, schluessel TEXT, text TEXT NOT NULL,
              aenderungen TEXT NOT NULL, am TEXT NOT NULL, rueckgaengig INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS schrank_buchung_schluessel ON schrank_buchung(schluessel);
            CREATE TABLE IF NOT EXISTS barcode (
              code TEXT PRIMARY KEY, produkt TEXT, marke TEXT, zutat TEXT, menge REAL, einheit TEXT, geaendert TEXT
            );
        """)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(einkauf)")}
        if "manuell" not in cols:  # check mark set/removed by hand: the pantry reconciliation leaves it alone
            c.execute("ALTER TABLE einkauf ADD COLUMN manuell INTEGER NOT NULL DEFAULT 0")
        if "schrank" not in cols:  # how much of it is in the pantry (text for the note)
            c.execute("ALTER TABLE einkauf ADD COLUMN schrank TEXT NOT NULL DEFAULT ''")
        if "mhd" not in {r["name"] for r in c.execute("PRAGMA table_info(schrank)")}:
            c.execute("ALTER TABLE schrank ADD COLUMN mhd TEXT NOT NULL DEFAULT '[]'")


def shelf_stable(name, cat=None):
    if (name or "").lower() in SHELF_STABLE_NAMES:
        return True
    return (cat if cat is not None else store.category(name)) in SHELF_STABLE_CATEGORIES


def _base(e, name):
    return store.base_unit(e or "", name)


def _text(amount, e):
    return "da" if amount is None else " ".join(x for x in (store.fmt_number(amount), e) if x)


# ---------- best before ----------
def day(v):
    """'2027-03-31' or '2027-03' (many packs only name the month: its last day) → 'YYYY-MM-DD', empty → None."""
    v = str(v or "").strip()
    if not v:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}", v):
            y, m = int(v[:4]), int(v[5:])
            d = date(y, m, 1) and date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
        else:
            d = date.fromisoformat(v) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None
    except ValueError:
        d = None
    if not d or not 2000 <= d.year < 2100:
        raise Error("Ungültiges Datum")
    return str(d)


def _packs(r):
    return json.loads(r["mhd"] or "[]")


def _tidy(packs, total):
    """Same dates together, the earliest first, and never more than there is: too much is taken from the earliest."""
    sums = {}
    for d, n in packs:
        sums[d] = None if total is None else sums.get(d, 0) + (n or 0)
    if total is None:
        return [[d, None] for d in sorted(sums)]
    out, excess = [], sum(sums.values()) - total
    for d in sorted(sums):
        off = min(max(excess, 0), sums[d])
        excess -= off
        if sums[d] - off > 1e-6:
            out.append([d, round(sums[d] - off, 6)])
    return out


def _fit(packs, old, new):
    """The packs after the amount went from old to new (None = amount unknown). What is used comes from the earliest pack,
    what is added has no date yet."""
    if new is None:
        return _tidy(packs, None)
    if old is None:  # now the amount is known: shared out evenly
        return _tidy([[d, new / len(packs)] for d, _ in packs], new)
    used = old - new
    if used > 0:
        out = []
        for d, n in packs:
            off = min(used, n)
            used -= off
            out.append([d, n - off])
        packs = out
    return _tidy(packs, new)


def _row(r):
    """A cupboard row as the API shows it. chargen adds up to the amount, a rest without a date comes last."""
    r = dict(r)
    packs = _packs(r)
    r.pop("mhd")
    rest = None if r["menge"] is None else round(r["menge"] - sum(n for _, n in packs), 6)
    if not packs or (rest or 0) > 1e-4:
        packs.append([None, rest])
    return {**r, "text": _text(r["menge"], r["einheit"]), "haltbar_bis": packs[0][0],
            "chargen": [{"haltbar_bis": d, "menge": n, "text": _text(n, r["einheit"])} for d, n in packs]}


# ---------- stock ----------
def overview():
    with store.con() as c:
        rows = [_row(r) for r in c.execute("SELECT * FROM schrank ORDER BY kategorie, name COLLATE NOCASE")]
        bookings = [dict(r) for r in c.execute("SELECT id, art, text, am, rueckgaengig FROM schrank_buchung ORDER BY id DESC LIMIT 8")]
        in_transit = [dict(r) for r in c.execute("SELECT name, menge, einheit, gesendet FROM unterwegs ORDER BY name")]
    return {"schrank": rows, "buchungen": bookings, "unterwegs": in_transit, "kategorien": sorted(SHELF_STABLE_CATEGORIES),
            "haltbar_namen": sorted(SHELF_STABLE_NAMES)}


def _find(c, name, e):
    """Existing row for the ingredient with a matching base (g to kg, Stück to no unit …)."""
    b = _base(e, name)[0]
    for r in c.execute("SELECT * FROM schrank WHERE name=? COLLATE NOCASE", (name,)):
        if _base(r["einheit"], name)[0] == b:
            return r
    return None


def stock_for(c, name, e):
    """For the shopping list: (available in the base unit of the need, text), or (None, text) = surely covered
        (spoonfuls from an opened pack), or (0, "") = nothing there."""
    rows = list(c.execute("SELECT * FROM schrank WHERE name=? COLLATE NOCASE", (name,)))
    if not rows:
        return 0, ""
    b, _ = _base(e, name)
    for r in rows:
        rb, rf = _base(r["einheit"], name)
        if rb == b and r["menge"] is not None:
            return r["menge"] * rf, _text(r["menge"], r["einheit"])
    if b == "el" or e in _SPOON_UNITS:  # spices, sauces: any pack in the pantry is enough for spoonfuls
        return None, _text(rows[0]["menge"], rows[0]["einheit"])
    if any(r["menge"] is None for r in rows):
        return None, "da"
    return 0, ""


def _apply(c, changes):
    """changes: [{name, einheit, kategorie, delta}] or [{id, setzen}] → writes them and returns the log for undo.
    mhd: dates of what is added, [[date, amount in the unit of the change]]. packs: the dates as they are afterwards."""
    log = []
    for a in changes:
        r = c.execute("SELECT * FROM schrank WHERE id=?", (a["id"],)).fetchone() if a.get("id") else _find(c, a["name"], a.get("einheit", ""))
        if r:
            old, packs = dict(r), a.get("mhd") or []
            if a.get("leer"):
                new = 0.0
            elif "setzen" in a:
                new = a["setzen"]  # None = there, amount unknown
            elif r["menge"] is None:
                new = None  # amount unknown: buying and using do not change that something is there
            else:  # delta in the unit of the change → unit of the row (same base, e.g. kg and g)
                fa, fr = _base(a.get("einheit") or r["einheit"], r["name"])[1], _base(r["einheit"], r["name"])[1]
                new = r["menge"] + a["delta"] * fa / fr
                packs = [[d, n * fa / fr] for d, n in packs]
            if new is not None and new <= 1e-6:
                c.execute("DELETE FROM schrank WHERE id=?", (r["id"],))
                log.append({"alt": old, "neu": None})
            else:
                mhd = json.dumps(_tidy(a["packs"] if "packs" in a else _fit(_packs(r), r["menge"], new) + packs, new))
                if new != r["menge"] or mhd != r["mhd"]:
                    c.execute("UPDATE schrank SET menge=?, mhd=?, geaendert=? WHERE id=?", (new, mhd, store.now(), r["id"]))
                    log.append({"alt": old, "neu": {**old, "menge": new, "mhd": mhd}})
        elif a.get("delta", 0) > 0 or "setzen" in a:
            amount = a["setzen"] if "setzen" in a else a["delta"]
            iid = c.execute("INSERT INTO schrank(name, menge, einheit, kategorie, notiz, mhd, geaendert) VALUES(?,?,?,?,?,?,?)",
                            (a["name"], amount, a.get("einheit", ""), a.get("kategorie") or store.category(a["name"]),
                             a.get("notiz", ""), json.dumps(_tidy(a.get("mhd") or [], amount)), store.now())).lastrowid
            log.append({"alt": None, "neu": dict(c.execute("SELECT * FROM schrank WHERE id=?", (iid,)).fetchone())})
    return log


def book(changes, kind, text, once_key=None):
    with store.lock, store.con() as c:
        if once_key and c.execute("SELECT 1 FROM schrank_buchung WHERE schluessel=? AND rueckgaengig=0", (once_key,)).fetchone():
            return None
        log = _apply(c, changes)
        if not log:
            return None
        return c.execute("INSERT INTO schrank_buchung(art, schluessel, text, aenderungen, am) VALUES(?,?,?,?,?)",
                         (kind, once_key, text, json.dumps(log, ensure_ascii=False), store.now())).lastrowid


def undo(bid):
    with store.lock, store.con() as c:
        b = c.execute("SELECT * FROM schrank_buchung WHERE id=? AND rueckgaengig=0", (bid,)).fetchone()
        if not b:
            raise Error("Buchung nicht gefunden oder schon zurückgenommen")
        for p in reversed(json.loads(b["aenderungen"])):
            if p["neu"] and not p["alt"]:
                c.execute("DELETE FROM schrank WHERE id=?", (p["neu"]["id"],))
            elif p["alt"]:
                a = p["alt"]
                r = c.execute("SELECT * FROM schrank WHERE id=?", (a["id"],)).fetchone()
                mhd = a.get("mhd", "[]")
                if r and ("mhd" not in a or r["mhd"] != (p["neu"] or {}).get("mhd")):  # dates set since then stay
                    mhd = json.dumps(_fit(_packs(r), r["menge"], a["menge"]))
                c.execute("INSERT OR REPLACE INTO schrank(id, name, menge, einheit, kategorie, notiz, mhd, geaendert) VALUES(?,?,?,?,?,?,?,?)",
                          (a["id"], a["name"], a["menge"], a["einheit"], a["kategorie"], a["notiz"], mhd, store.now()))
        c.execute("UPDATE schrank_buchung SET rueckgaengig=1 WHERE id=?", (bid,))
        c.execute("DELETE FROM friedhof WHERE buchung=?", (bid,))  # thrown away (graveyard.py): back again
    return {"ok": True}


def throw_away(iid, until, n=None):
    """One pack (until: its date, None = the rest without a date), n = only so much of it → (row before, amount, booking)."""
    with store.con() as c:
        r = c.execute("SELECT * FROM schrank WHERE id=?", (iid,)).fetchone()
    pack = next((p for p in _row(r)["chargen"] if p["haltbar_bis"] == until), None) if r else None
    if not pack:
        raise Error("Nicht im Schrank")
    there = pack["menge"]
    n = there if n is None or there is None else min(n, there)
    packs = [[d, m - (n or 0) if d == until and m is not None else m] for d, m in _packs(r) if d != until or there is not None]
    new = None if there is None else r["menge"] - n
    bid = book([{"id": iid, "setzen": new, "leer": there is None and not packs, "packs": packs}], "weg",
               "Weggeworfen: " + (f"{_text(n, r['einheit'])} " if n is not None else "") + r["name"])
    if not bid:  # somebody else was faster
        raise Error("Nicht im Schrank")
    return dict(r), n, bid


def bring_back(c, row, n, until, bid):
    """The pack was not thrown away after all, perhaps long after: adds it to what is there now."""
    a = {"name": row["name"], "einheit": row["einheit"], "kategorie": row["kategorie"], "notiz": row["notiz"], "mhd": [[until, n]] if until else []}
    there = _find(c, row["name"], row["einheit"])
    if there and n is None and there["menge"] is not None:  # how much of it has this date? Nobody knows
        a["mhd"] = []
    _apply(c, [{**a, **({"delta": n or 0} if there else {"setzen": n})}])
    c.execute("UPDATE schrank_buchung SET rueckgaengig=1 WHERE id=?", (bid,))


def change(iid, b):
    """By hand: {menge, einheit, notiz, leer} and the dates: haltbar_bis for everything or chargen [{haltbar_bis, menge}].
    Without menge and leer the amount stays."""
    with store.con() as c:
        r = c.execute("SELECT menge FROM schrank WHERE id=?", (iid,)).fetchone()
    if not r:
        raise Error("Nicht im Schrank")
    packs = None
    if b.get("chargen") is not None:
        try:
            packs = [[day(x.get("haltbar_bis")), max(0.0, float(x.get("menge") or 0))] for x in b["chargen"][:50]]
        except (AttributeError, TypeError, ValueError):
            raise Error("Ungültiger Wert: chargen") from None
        packs = [p for p in packs if p[0]]
    elif "haltbar_bis" in b:
        d = day(b["haltbar_bis"])
        packs = [[d, float("inf")]] if d else []
    out = {"ok": True, "buchung": None}
    if "menge" in b or b.get("einheit") is not None or b.get("leer"):
        out = set_amount(iid, b.get("menge", r["menge"]), b.get("einheit"), bool(b.get("leer")), b.get("notiz"), packs)
    elif b.get("notiz") is not None:
        with store.lock, store.con() as c:
            c.execute("UPDATE schrank SET notiz=? WHERE id=?", (str(b["notiz"])[:200], iid))
    if packs is not None and not b.get("leer"):
        with store.lock, store.con() as c:
            r = c.execute("SELECT menge FROM schrank WHERE id=?", (iid,)).fetchone()
            if r:
                packs = [[d, r["menge"] if n == float("inf") else n] for d, n in packs]
                c.execute("UPDATE schrank SET mhd=? WHERE id=?", (json.dumps(_tidy(packs, r["menge"])), iid))
    return out


def set_amount(iid, amount=None, unit=None, empty=False, note=None, packs=None):
    """Set the amount or empty (row goes away). packs: the dates as they are afterwards, part of the booking for undo."""
    amount = None if amount in (None, "") else float(amount)
    with store.con() as c:
        r = c.execute("SELECT * FROM schrank WHERE id=?", (iid,)).fetchone()
    if not r:
        raise Error("Nicht im Schrank")
    if unit is not None and store.unit(unit) != r["einheit"]:
        with store.lock, store.con() as c:
            c.execute("UPDATE schrank SET einheit=? WHERE id=?", (store.unit(unit), iid))
        if packs is None and r["menge"] and amount is not None:  # 1 pack is 500 g now: the packs with a date grow along
            packs = [[d, n * amount / r["menge"]] for d, n in _packs(r)]
    if note is not None:
        with store.lock, store.con() as c:
            c.execute("UPDATE schrank SET notiz=? WHERE id=?", (str(note)[:200], iid))
    dates = {} if packs is None or amount == r["menge"] else {"packs": [[d, amount if n == float("inf") else n] for d, n in packs]}
    bid = book([{"id": iid, "setzen": amount, "leer": empty, **dates}], "hand",
               f"{r['name']}: {'leer' if empty else _text(amount, store.unit(unit) if unit else r['einheit'])}")
    return {"ok": True, "buchung": bid}


def add(name, amount=None, unit="", category=None, note="", until=None):
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
    if not name:
        raise Error("Was kommt in den Schrank?")
    e = store.unit(unit)
    m = None if amount in (None, "") else float(str(amount).replace(",", "."))
    cat = category or store.category(name)
    until = day(until)
    mhd = [[until, m]] if until else []
    with store.con() as c:
        existing = _find(c, name, e)
    if existing and m is not None and existing["menge"] is not None:  # already there: add to it
        bid = book([{"name": name, "einheit": e, "delta": m, "mhd": mhd}], "hand", f"+ {_text(m, e)} {name}")
    elif existing:
        bid = book([{"id": existing["id"], "setzen": m, "mhd": mhd}], "hand", f"{name}: {_text(m, e)}")
    else:
        bid = book([{"name": name, "einheit": e, "kategorie": cat, "setzen": m, "notiz": note, "mhd": mhd}], "hand", f"{name}: {_text(m, e)}")
    return {"ok": True, "buchung": bid}


# ---------- bought (Bring) ----------
def remember_sent(lines):
    """lines: [{name, menge, einheit}] from the list that just went to Bring (only shelf-stable items are kept)."""
    with store.lock, store.con() as c:
        for z in lines:
            if shelf_stable(z["name"]):
                c.execute("DELETE FROM unterwegs WHERE name=? COLLATE NOCASE", (z["name"],))
                c.execute("INSERT INTO unterwegs(name, menge, einheit, gesendet) VALUES(?,?,?,?)",
                          (z["name"], z.get("menge"), z.get("einheit") or "", store.now()))


def _pack_in_grams(c, name, amount, e):
    """1 pack of chia seeds → 250 g, if a barcode knows the pack size."""
    if e not in ("Packung", "Dose", "Glas", "Flasche", "Tube", "Becher") or not amount:
        return amount, e
    r = c.execute("SELECT menge, einheit FROM barcode WHERE zutat=? COLLATE NOCASE AND menge > 0 ORDER BY geaendert DESC", (name,)).fetchone()
    return (amount * r["menge"], r["einheit"]) if r else (amount, e)


def check_purchases(fetch_bring, force=False):
    """fetch_bring: function that fetches the Bring list ({purchase, recently}). Books what was checked off."""
    with _lock:
        if not force and time.time() - _last_checked.get("t", 0.0) < 600:
            return None
        _last_checked["t"] = time.time()
        with store.con() as c:
            pending = [dict(r) for r in c.execute("SELECT * FROM unterwegs")]
        if not pending:
            return {"gebucht": []}
        cur = fetch_bring()
        bought = {p["name"].lower() for p in cur.get("recently") or []}
        still_open = {p["name"].lower() for p in cur.get("purchase") or []}
        deltas, drop, texts = [], [], []
        cutoff = (datetime.now(timezone.utc) - timedelta(days=21)).isoformat()
        with store.con() as c:
            for u in pending:
                n = u["name"].lower()
                if n in bought and n not in still_open:
                    m, e = _pack_in_grams(c, u["name"], u["menge"], u["einheit"])
                    deltas.append({"name": u["name"], "einheit": e, "delta": m or 1, "kategorie": store.category(u["name"])})
                    texts.append(f"{_text(m or 1, e)} {u['name']}")
                    drop.append(u["id"])
                elif n not in still_open and n not in bought or u["gesendet"] < cutoff:
                    drop.append(u["id"])  # deleted in Bring or too old: not bought
        bid = book(deltas, "kauf", "Gekauft: " + ", ".join(texts)) if deltas else None
        with store.lock, store.con() as c:
            for i in drop:
                c.execute("DELETE FROM unterwegs WHERE id=?", (i,))
        return {"gebucht": texts, "buchung": bid}


# ---------- cooking ----------
def _usage(slug, factor, ingredients=None):
    """Shelf-stable ingredients of a recipe with amount × factor that are in the pantry. ingredients: what was really used
    instead, [{name, menge, einheit}] (frozen blocks: tuned to packs, perhaps with another side dish)."""
    r = store.recipe(slug)
    out, texts = [], []
    with store.con() as c:
        for z in r["zutaten"] if ingredients is None else ingredients:
            if not z["name"] or not z["menge"] or not shelf_stable(z["name"]):
                continue
            if z["einheit"] in _SPOON_UNITS:
                continue  # spoonfuls from the pack: the stock stays „da“
            row = _find(c, z["name"], z["einheit"])
            if not row or row["menge"] is None:
                continue
            m = z["menge"] * factor
            out.append({"name": z["name"], "einheit": z["einheit"], "delta": -m})
            texts.append(f"{_text(round(m, 1), z['einheit'])} {z['name']}")
    return r, out, texts


def cook(slug, factor, once_key):
    r, deltas, texts = _usage(slug, factor)
    if not deltas:
        return None
    bid = book(deltas, "kochen", f"{r['name']}: " + ", ".join(texts), once_key)
    return {"buchung": bid, "text": "Aus dem Schrank: " + ", ".join(texts)} if bid else None


def cook_used(slug, ingredients, nr):
    """Cooked with other amounts than the recipe's: book exactly these, once per cooking (nr from the app)."""
    if not isinstance(ingredients, list) or len(ingredients) > 80 or not all(isinstance(z, dict) for z in ingredients):
        raise Error("Ungültiger Wert: zutaten")
    used = []
    for z in ingredients:
        try:
            m = float(z.get("menge") or 0)
        except (TypeError, ValueError):
            raise Error("Ungültiger Wert: menge") from None
        if 0 < m < 1e6:
            used.append({"name": str(z.get("name") or "")[:120], "menge": m, "einheit": str(z.get("einheit") or "")[:20]})
    r, deltas, texts = _usage(slug, 1, used)
    bid = book(deltas, "kochen", f"{r['name']}: " + ", ".join(texts), f"bloecke:{r['slug']}:{str(nr or date.today())[:40]}") if deltas else None
    return {"buchung": bid, "text": "Aus dem Schrank: " + ", ".join(texts)} if bid else None


def cook_plan_entry(eid):
    """Cooking day from the plan (Gegessen or cooking mode): only once per entry."""
    try:
        e = store.plan_entry(int(eid))
    except (Error, ValueError):
        return None
    if not e["rezept_id"]:
        return None
    r = store.recipe(e["rezept_id"])
    return cook(r["slug"], e["scale"] or 1, f"plan:{e['id']}")


def cook_free(slug, portions):
    """Cooking mode without a plan entry: matching plan entry today or yesterday, otherwise by servings."""
    today = date.today()
    with store.con() as c:
        r = store.recipe(slug)
        e = c.execute("""SELECT p.id FROM plan p WHERE p.rezept_id=? AND p.datum BETWEEN ? AND ?
                         AND NOT EXISTS (SELECT 1 FROM schrank_buchung b WHERE b.schluessel = 'plan:' || p.id AND b.rueckgaengig=0)
                         ORDER BY p.datum DESC LIMIT 1""", (r["id"], str(today - timedelta(days=1)), str(today))).fetchone()
    if e:
        return cook_plan_entry(e["id"])
    return cook(slug, float(portions or r["portionen"]) / float(r["portionen"] or 1), f"koch:{slug}:{today}")


def cook_mealprep(day, slugs):
    """Meal prep done: all cooking days of these recipes from the prep day to 8 days later."""
    d = date.fromisoformat(day)
    with store.con() as c:
        ids = [r["id"] for r in c.execute("""SELECT p.id FROM plan p JOIN rezept r ON r.id = p.rezept_id
                                             WHERE p.datum BETWEEN ? AND ? AND r.slug IN (%s)""" % ",".join("?" * len(slugs)),
                                          (str(d), str(d + timedelta(days=8)), *slugs))]
    texts, bookings = [], []
    for i in ids:
        x = cook_plan_entry(i)
        if x:
            texts.append(x["text"].replace("Aus dem Schrank: ", ""))
            bookings.append(x["buchung"])
    return {"buchungen": bookings, "text": ("Aus dem Schrank: " + "; ".join(texts)) if texts else ""}


# ---------- what can I cook with what is there ----------
# never counted, neither as there nor as missing: basics every kitchen has. The household's „always at home“ list
# (meta immer_da, also used by the shopping list) is left out the same way.
BASICS = {"salz", "pfeffer", "schwarzer pfeffer", "wasser", "öl", "olivenöl", "rapsöl", "sonnenblumenöl", "pflanzenöl",
          "speiseöl", "salt", "pepper", "black pepper", "water", "oil", "olive oil", "vegetable oil", "sunflower oil",
          "rapeseed oil", "canola oil", "salt and pepper", "salz und pfeffer", "eis", "ice", "eiswürfel", "ice cubes"}
_NOISE = {"tk", "tiefgekühlt", "tiefgekühlte", "tiefgekühlter", "gefroren", "gefrorene", "gefrorener", "frozen", "bio",
          "frisch", "frische", "frischer", "fresh", "eingefroren", "portion", "portionen"}


def _key(name):
    """Comparable form of an ingredient name: lower case, without brackets, frozen/organic words and punctuation."""
    s = re.sub(r"\([^)]*\)", " ", str(name or "").lower())
    s = re.sub(r"[^\wäöüß ]+", " ", s)
    return " ".join(w for w in s.split() if w not in _NOISE)


def _stem(s):
    """Crude singular for German and English endings, enough to match „Kichererbsen“ with „Kichererbse“, „tomatoes“ with „tomato“."""
    for end in ("es", "en", "n", "e", "s"):
        if s.endswith(end) and len(s) - len(end) >= 4:
            return s[:-len(end)]
    return s


def _same(a, b):
    """Is the stock item a the ingredient b? Equal, or one ends with the other (German compounds: „Blattspinat“ is
    „Spinat“, „Rinderhackfleisch“ is „Hackfleisch“; English „baby spinach“ is „spinach“)."""
    if not a or not b:
        return False
    a, b = _stem(a), _stem(b)
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    if short in _STRICT or _stem(short) in _STRICT:  # „Kokosmilch“ is no „Milch“, „peanut butter“ no „butter“
        return False
    return len(short) >= 4 and long_.endswith(short)


_STRICT = {_stem(w) for w in ("milch", "butter", "mehl", "essig", "sauce", "soße", "sosse", "brühe", "creme", "sahne", "pulver",
                              "saft", "paste", "mark", "käse", "milk", "flour", "vinegar", "stock", "broth", "powder", "juice",
                              "cheese", "cream", "sugar", "zucker")}


def _stock(c):
    """Everything in the cupboard and freezer: [{key, name, quelle: schrank|vorrat, menge, einheit, bald, haltbar_bis, text}]."""
    out, today, days = [], date.today(), household.get()["expiry_days"]  # „soon“ = within the lead time of the reminder
    for r in c.execute("SELECT * FROM schrank WHERE menge IS NULL OR menge > 0"):
        until = next((d for d, _ in _packs(r) if d >= str(today)), None)  # long expired: no reason to cook it now
        out.append({"key": _key(r["name"]), "name": r["name"], "quelle": "schrank", "menge": r["menge"], "einheit": r["einheit"],
                    "bald": bool(until) and (date.fromisoformat(until) - today).days <= days, "haltbar_bis": until,
                    "text": _text(r["menge"], r["einheit"])})
    for r in c.execute("SELECT * FROM vorrat WHERE anzahl > 0"):
        soon = False
        if r["haltbar_bis"]:
            try:
                soon = (date.fromisoformat(r["haltbar_bis"]) - today).days <= days
            except ValueError:
                pass
        out.append({"key": _key(r["name"]), "name": r["name"], "quelle": "vorrat", "menge": r["anzahl"], "einheit": r["einheit"],
                    "bald": soon, "haltbar_bis": r["haltbar_bis"], "slug": r["recipe_slug"] or "",
                    "text": f"{store.fmt_number(r['anzahl'])} {r['einheit']}".strip()})
    return out


def _always(c):
    import shopping  # late import: shopping imports pantry
    r = c.execute("SELECT value FROM meta WHERE key='immer_da'").fetchone()
    a = json.loads(r["value"]) if r else shopping.ALWAYS_DEFAULT
    return {n.lower() for n in a.get("namen") or []}, {k.lower() for k in a.get("kategorien") or []}


def _enough(item, z):
    """False if the cupboard amount is known, in the same base and clearly less than the recipe needs."""
    if item["quelle"] != "schrank" or item["menge"] is None or not z["menge"]:
        return True
    bi, fi = _base(item["einheit"], z["name"])
    bz, fz = _base(z["einheit"], z["name"])
    return bi != bz or item["menge"] * fi >= z["menge"] * fz * 0.8


def cookable(limit=30, slug=None):
    """Own recipes ranked by how much of them is in the cupboard and freezer, what runs out soon first.
    → {"rezepte": [{slug, name, …, da, fehlt, knapp, treffer, gesamt, quote, bald}], "bald": [stock items running out], "vorrat": n}.
    Salt, pepper, oil, water and the „always at home“ list are left out of the count."""
    with store.con() as c:
        stock = _stock(c)
        names, cats = _always(c)
        lexicon = {r["name"].lower(): r["kategorie"] for r in c.execute("SELECT name, kategorie FROM zutat")}
    ready = {s["slug"] for s in stock if s["quelle"] == "vorrat" and s.get("slug")}  # frozen portions of a recipe
    stock = [s for s in stock if s["key"] and not (s["quelle"] == "vorrat" and s.get("slug"))]
    out = []
    for r in store.all_recipes():
        if slug and r["slug"] != slug:
            continue
        have, missing, low, seen = [], [], [], set()
        for z in r["zutaten"]:
            k = _key(z["name"])
            if not k or k in seen:
                continue
            seen.add(k)
            low_name = z["name"].lower()
            if k in BASICS or low_name in BASICS or low_name in names or lexicon.get(low_name, "").lower() in cats:
                continue
            hit = next((s for s in stock if _same(s["key"], k)), None)
            if hit and _enough(hit, z):
                have.append({"name": z["name"], "quelle": hit["quelle"], "vorrat": hit["name"], "text": hit["text"], "bald": hit["bald"]})
            else:
                miss = {"name": z["name"], "menge": z["menge"] or None, "einheit": z["einheit"]}
                (low if hit else missing).append({**miss, **({"vorrat": hit["text"]} if hit else {})})
        total = len(have) + len(missing) + len(low)
        if not total or (not have and not low and not slug):
            continue
        n = r["naehrwerte"] or {}
        z = r.get("zeiten") or {}
        out.append({"slug": r["slug"], "name": r["name"], "bild": bool(r["bild"]), "id": r["id"], "kcal": n.get("kcal"),
                    "zeit": z.get("gesamt") or z.get("kochen") or "", "portionen": r["portionen"], "bewertung": r["bewertung"],
                    "kategorien": r["kategorien"], "da": have, "fehlt": missing, "knapp": low, "treffer": len(have), "gesamt": total,
                    "quote": round(len(have) / total, 2), "bald": sum(1 for h in have if h["bald"]),
                    "eingefroren": r["slug"] in ready})
    out.sort(key=lambda x: (-(x["quote"] + 0.15 * min(x["bald"], 2)), len(x["fehlt"]) + len(x["knapp"]), -(x["bewertung"] or 0), x["name"].lower()))
    soon = sorted((s for s in _stock_soon()), key=lambda s: s["haltbar_bis"] or "")
    return {"rezepte": out[:max(1, min(int(limit or 30), 200))], "bald": soon, "vorrat": len(stock)}


def _stock_soon():
    with store.con() as c:
        return [{k: s[k] for k in ("name", "quelle", "text", "haltbar_bis")} for s in _stock(c) if s["bald"]]


def missing_to_list(slug, portions, always):
    """Only what is missing (or too little) for a recipe onto the shopping list, scaled to the servings."""
    found = cookable(slug=slug)["rezepte"]
    if not found:
        raise Error("Rezept nicht gefunden")
    r = found[0]
    names = {z["name"].lower() for z in r["fehlt"] + r["knapp"]}
    if not names:
        return {"ok": True, "name": r["name"], "zeilen_neu": 0, "fehlt": [], "fehler": []}
    factor = max(0.1, float(portions or r["portionen"] or 1)) / float(r["portionen"] or 1)
    res = store.add_to_list([(slug, factor)], always, only=names)
    return {"ok": True, "name": r["name"], "fehlt": sorted(names), **res}


# ---------- barcode (Open Food Facts) ----------
OFF = "https://world.openfoodfacts.org/api/v2/product/{}.json?fields=product_name,product_name_de,generic_name_de,brands,quantity,product_quantity,product_quantity_unit"


def _guess_ingredient(product):
    """Longest lexicon name contained in the product name (ignoring spaces and hyphens)."""
    norm = lambda s: re.sub(r"[\s\-]+", "", s.lower())  # noqa: E731
    p = norm(product)
    with store.con() as c:
        names = [r["name"] for r in c.execute("SELECT name FROM zutat")]
    hits = [n for n in names if len(n) >= 3 and norm(n) in p]
    return max(hits, key=len) if hits else ""


def barcode(code):
    code = re.sub(r"\D", "", str(code or ""))
    if not 6 <= len(code) <= 14:
        raise Error("Ungültiger Barcode")
    with store.con() as c:
        r = c.execute("SELECT * FROM barcode WHERE code=?", (code,)).fetchone()
    if r:
        d = dict(r)
        return {**d, "kategorie": store.category(d["zutat"]) if d["zutat"] else "Sonstiges", "bekannt": True,
                "im_schrank": _in_pantry(d["zutat"])}
    req = urllib.request.Request(OFF.format(code), headers={"User-Agent": "Kombuese (self-hosted kitchen app)"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            j = json.load(resp)
    except Exception:  # noqa: BLE001
        j = {}
    p = j.get("product") or {}
    product = (p.get("product_name_de") or p.get("product_name") or p.get("generic_name_de") or "").strip()
    amount, unit = None, ""
    try:
        if p.get("product_quantity"):
            amount = float(p["product_quantity"])
            unit = {"g": "g", "ml": "ml", "kg": "g", "l": "ml"}.get((p.get("product_quantity_unit") or "g").lower(), "g")
            if (p.get("product_quantity_unit") or "").lower() in ("kg", "l"):
                amount *= 1000
    except (TypeError, ValueError):
        pass
    if not amount:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|cl)\b", str(p.get("quantity") or ""), re.I)
        if m:
            amount = float(m.group(1).replace(",", ".")) * {"kg": 1000, "l": 1000, "cl": 10}.get(m.group(2).lower(), 1)
            unit = "g" if m.group(2).lower() in ("g", "kg") else "ml"
    ingredient = _guess_ingredient(product) if product else ""
    return {"code": code, "produkt": product, "marke": (p.get("brands") or "").split(",")[0].strip(), "zutat": ingredient or product,
            "menge": amount, "einheit": unit, "kategorie": store.category(ingredient) if ingredient else "Sonstiges",
            "bekannt": False, "gefunden": bool(product), "im_schrank": _in_pantry(ingredient or product)}


def _in_pantry(name):
    if not name:
        return []
    with store.con() as c:
        return [_row(r) for r in c.execute("SELECT * FROM schrank WHERE name=? COLLATE NOCASE", (name,))]


def book_barcode(code, ingredient, amount, unit, action, category=None, product="", brand="", until=None):
    """action: rein (pack into the pantry) | leer (pack used up, subtract) | merken (only remember the mapping)."""
    code = re.sub(r"\D", "", str(code or ""))
    ingredient = re.sub(r"\s+", " ", str(ingredient or "")).strip()[:120]
    if not code or not ingredient:
        raise Error("Barcode und Zutat nötig")
    until = day(until)
    e = store.unit(unit) if unit else "Packung"
    m = float(str(amount).replace(",", ".")) if amount not in (None, "") else (1 if e == "Packung" else None)
    with store.lock, store.con() as c:
        c.execute("""INSERT INTO barcode(code, produkt, marke, zutat, menge, einheit, geaendert) VALUES(?,?,?,?,?,?,?)
                     ON CONFLICT(code) DO UPDATE SET zutat=excluded.zutat, menge=excluded.menge, einheit=excluded.einheit,
                     produkt=COALESCE(NULLIF(excluded.produkt,''), produkt), marke=COALESCE(NULLIF(excluded.marke,''), marke),
                     geaendert=excluded.geaendert""", (code, product, brand, ingredient, m, e, store.now()))
        if category:
            c.execute("INSERT INTO zutat(name, kategorie) VALUES(?,?) ON CONFLICT(name) DO NOTHING", (ingredient, category))
    if action == "rein":
        deltas, extra, mhd = [], 0.0, [[until, m or 1]] if until else []
        if e in ("g", "ml") and m:  # „1 Packung Chiasamen“ from shopping: now the pack size is known → in grams
            with store.con() as c:
                for r in c.execute("SELECT * FROM schrank WHERE name=? COLLATE NOCASE AND einheit IN ('Packung','Dose','Glas','Flasche','Tube','Becher') "
                                   "AND menge IS NOT NULL", (ingredient,)):
                    deltas.append({"id": r["id"], "leer": True})
                    extra += r["menge"] * m
                    mhd += [[d, n * m] for d, n in _packs(r)]
        deltas.append({"name": ingredient, "einheit": e, "delta": (m or 1) + extra, "mhd": mhd, "kategorie": category or store.category(ingredient)})
        bid = book(deltas, "scan", f"Gescannt: + {_text(m, e)} {ingredient}" + (f" (Packung im Schrank jetzt in {e})" if extra else ""))
    elif action == "leer":
        bid = book([{"name": ingredient, "einheit": e, "delta": -(m or 1)}], "scan", f"Aufgebraucht: {_text(m, e)} {ingredient}")
    else:
        bid = None
    return {"ok": True, "buchung": bid}
