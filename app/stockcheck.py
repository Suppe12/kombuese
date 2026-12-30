"""A regular look into fridge, cupboard and freezer (#114): is what the app shows still there?

Every place has its own interval in days (household setting stock_check, 0 = never). A place is due when the last check is that long ago
and something in it was not touched since. The check lists only those things and what is past its date; „empty“ and „thrown away“ use
the usual endpoints at once, finishing it stores the date (meta „vorrat_check“). Frozen blocks have their own view with every unit."""
import json
from datetime import date, timedelta

import household
import places
import store
from store import Error


def settings():
    return household.get()["stock_check"]


def save(b):
    if not isinstance(b, dict) or not b or not all(p in places.PLACES and household.lead_days(v) is not None for p, v in b.items()):
        raise Error("Ungültiger Wert: check")
    household.save({"stock_check": {**settings(), **b}})


def _last(c):
    r = c.execute("SELECT value FROM meta WHERE key='vorrat_check'").fetchone()
    return json.loads(r["value"]) if r else {}


def _untouched(c, place, days, today):
    """[{quelle, id, name, menge, einheit, haltbar_bis, seit, alt}]: not changed for that many days, or past its date."""
    limit, out = str(today - timedelta(days=days)), []
    rows = [("schrank", r["id"], r["name"], r["menge"], r["einheit"], min([d for d, _ in json.loads(r["mhd"] or "[]") if d], default=None), r["geaendert"])
            for r in c.execute("SELECT * FROM schrank WHERE ort=? ORDER BY name COLLATE NOCASE", (place,))]
    if place == "tk":
        rows += [("vorrat", r["id"], r["name"], r["anzahl"], r["einheit"], r["haltbar_bis"], r["geaendert"] or r["eingefroren"])
                 for r in c.execute("SELECT * FROM vorrat WHERE anzahl > 0 ORDER BY name COLLATE NOCASE")]
    for source, iid, name, n, unit, until, changed in rows:
        since = str(changed or "")[:10]
        old = since <= limit
        if old or until and until < str(today):
            out.append({"quelle": source, "id": iid, "name": name, "menge": n, "einheit": unit, "haltbar_bis": until, "seit": since or None, "alt": old})
    return out


def due(today=None):
    """For the start page: [{ort, anzahl}] of the places that are due."""
    today, out = today or date.today(), []
    with store.con() as c:
        last = _last(c)
        for p in places.PLACES:
            days = settings()[p]
            if days and last.get(p, "") <= str(today - timedelta(days=days)):
                n = sum(x["alt"] for x in _untouched(c, p, days, today))
                if n:
                    out.append({"ort": p, "anzahl": n})
    return out


def look(place, today=None):
    """The list to go through. Started by hand it is never empty as long as something lies there."""
    if place not in places.PLACES:
        raise Error("Ungültiger Wert: ort")
    today = today or date.today()
    with store.con() as c:
        rows = _untouched(c, place, settings()[place] or 7, today)
        if not any(x["alt"] for x in rows):
            rows = _untouched(c, place, 0, today)
        return {"ort": place, "zuletzt": _last(c).get(place), "posten": rows}


def done(place, today=None):
    if place not in places.PLACES:
        raise Error("Ungültiger Wert: ort")
    with store.lock, store.con() as c:
        last = {**_last(c), place: str(today or date.today())}
        c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('vorrat_check',?)", (json.dumps(last),))
    return {"ok": True}
