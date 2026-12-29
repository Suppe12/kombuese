"""Food graveyard (#113): what was thrown away, with a little statistics (table friedhof).

A stone keeps the row it came from (zeile), so it can go back to where it was: cupboard (quelle schrank, through a booking of
pantry.py), freezer (vorrat) or frozen blocks (block). quelle hand: buried without ever being in the pantry."""
import json
import re
from collections import Counter
from datetime import date

import freezer
import pantry
import store
from store import Error

SHOWN = 200


def init():
    with store.con() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS friedhof (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              am TEXT NOT NULL,                    -- YYYY-MM-DD
              name TEXT NOT NULL,
              menge REAL,                          -- NULL = amount unknown
              einheit TEXT NOT NULL DEFAULT '',
              quelle TEXT NOT NULL,                -- schrank | vorrat | block | hand
              haltbar_bis TEXT,
              buchung INTEGER,                     -- schrank: the booking
              zeile TEXT                           -- JSON: what is needed to bring it back
            )""")


def _amount(v):
    if v in (None, ""):
        return None
    try:
        n = float(str(v).replace(",", "."))
    except ValueError:
        n = 0
    if not 0 < n < 1e6:
        raise Error("Ungültige Menge")
    return round(n, 6)


def _id(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def bury(b):
    """{quelle, id, menge, haltbar_bis}: menge missing = all of it; haltbar_bis says which pack in the cupboard.
    quelle hand: {name, menge, einheit, haltbar_bis}. → {ok, id, name}"""
    source, n, booking, row = b.get("quelle"), _amount(b.get("menge")), None, None
    if source == "hand":
        name = re.sub(r"\s+", " ", str(b.get("name") or "")).strip()[:120]
        if not name:
            raise Error("Name fehlt")
        unit, until = store.unit(str(b.get("einheit") or "")[:20]), pantry.day(b.get("haltbar_bis"))
    elif source == "schrank":
        row, n, booking = pantry.throw_away(_id(b.get("id")), pantry.day(b.get("haltbar_bis")), n)
        name, unit, until = row["name"], row["einheit"], pantry.day(b.get("haltbar_bis"))
    elif source == "vorrat":
        with store.lock, store.con() as c:
            row = freezer.take(c, _id(b.get("id")), n or 1e9)
        if not row:
            raise Error("Nicht mehr im Gefrierschrank")
        name, n, unit, until = row["zeile"]["name"], row["n"], row["zeile"]["einheit"], row["zeile"]["haltbar_bis"]
    elif source == "block":
        with store.lock, store.con() as c:
            r = c.execute("SELECT * FROM block WHERE id=? AND n>0", (_id(b.get("id")),)).fetchone()
            if not r:
                raise Error("Block nicht gefunden")
            row, n = dict(r), min(r["n"], n or r["n"])
            c.execute("UPDATE block SET n=round(n-?, 2), geaendert=? WHERE id=?", (n, store.now(), r["id"]))
        name, unit, until = row["name"], "", row["haltbar_bis"]
    else:
        raise Error("Ungültiger Wert: quelle")
    with store.lock, store.con() as c:
        gid = c.execute("INSERT INTO friedhof(am, name, menge, einheit, quelle, haltbar_bis, buchung, zeile) VALUES(?,?,?,?,?,?,?,?)",
                        (str(date.today()), name, n, unit, source, until, booking, json.dumps(row, ensure_ascii=False) if row else None)).lastrowid
    return {"ok": True, "id": gid, "name": name}


def revive(gid):
    """Not thrown away after all: back to where it was; the stone goes."""
    with store.lock, store.con() as c:
        g = c.execute("SELECT * FROM friedhof WHERE id=?", (gid,)).fetchone()
        if not g:
            raise Error("Kein Grab gefunden")
        row = json.loads(g["zeile"]) if g["zeile"] else None
        if g["quelle"] == "schrank":
            pantry.bring_back(c, row, g["menge"], g["haltbar_bis"], g["buchung"])
        elif g["quelle"] == "vorrat":
            freezer.put_back(c, row)
        elif g["quelle"] == "block":
            if not c.execute("UPDATE block SET n=round(n+?, 2), geaendert=? WHERE id=?", (g["menge"], store.now(), row["id"])).rowcount:
                row = {**row, "n": g["menge"], "geaendert": store.now()}  # used up long ago, the row is gone
                c.execute(f"INSERT INTO block({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
        c.execute("DELETE FROM friedhof WHERE id=?", (gid,))
    return {"ok": True, "name": g["name"]}


def count():
    with store.con() as c:
        return c.execute("SELECT COUNT(*) FROM friedhof").fetchone()[0]


def overview():
    """{steine: [{id, am, name, menge, einheit, quelle, haltbar_bis, tage}], statistik}. tage: days past the date when it was
    thrown away, negative = before, None = no date."""
    today, out = date.today(), []
    with store.con() as c:
        for r in c.execute("SELECT id, am, name, menge, einheit, quelle, haltbar_bis FROM friedhof ORDER BY am DESC, id DESC"):
            try:
                days = (date.fromisoformat(r["am"]) - date.fromisoformat(r["haltbar_bis"] or "")).days
            except ValueError:  # no date, or one like 2027-02-30 from the freezer
                days = None
            out.append({**dict(r), "tage": days})
    names = {}
    for x in out:
        names.setdefault(x["name"].lower(), x["name"])
    often = [{"name": names[k], "n": n} for k, n in Counter(x["name"].lower() for x in out).most_common(3) if n > 1]
    late = max((x for x in out if (x["tage"] or 0) > 0), key=lambda x: x["tage"], default=None)
    return {"steine": out[:SHOWN], "statistik": {
        "jahr": today.year, "im_jahr": sum(x["am"][:4] == str(today.year) for x in out), "gesamt": len(out), "haeufig": often,
        "laengste": {"name": late["name"], "tage": late["tage"]} if late else None,
        "seit_tagen": (today - date.fromisoformat(out[0]["am"])).days if out else None}}
