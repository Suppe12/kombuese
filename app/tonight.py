"""„What do we eat today?“ (#112): up to ROUNDS times three dishes, without AI.

Each round has one from the freezer (what expires first), one for which most is there (pantry.cookable) and a
quick favourite (at least 4 stars, at most 30 minutes, not eaten for the longest time). When a kind runs out, other own
recipes fill the round. Left out: what was eaten or planned yesterday, today or in the next days, and disliked ingredients."""
import json
import re
from datetime import date, timedelta

import freezer
import household
import pantry
import store

ROUNDS = 6
QUICK = 30       # minutes
STARS = 4
AT_HOME = 0.6    # share of the ingredients that has to be there
TO_BUY = 2       # and no more than this to buy
AHEAD = 6        # days


def minutes(v):
    """„45 min“, „1 h 20 min“, „1 Std. 10 Min.“, „1,5 Stunden“, „20–30 min“ (the longer one), „0:45“ → minutes or None."""
    s = str(v or "").lower().replace(",", ".").replace("½", ".5")
    s = re.sub(r"\d+(?:\.\d+)?\s*(?:-|–|bis|to)\s*(?=\d)", "", s)
    m = re.search(r"\b(\d{1,2}):([0-5]\d)\b", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    h = re.search(r"(\d*\.?\d+)\s*(?:h\b|hr|std|stunde|hour)", s)
    n = re.search(r"(\d+(?:\.\d+)?)\s*(?:m\b|min)", s)
    if h or n:
        return round((float(h.group(1)) * 60 if h else 0) + (float(n.group(1)) if n else 0)) or None
    return int(s) if re.fullmatch(r"\s*\d{1,3}\s*", s) else None


def _time(r):
    """Whole time. Without it only preparation and cooking together count: cooking alone would look too quick."""
    z = r.get("zeiten") or {}
    if z.get("gesamt"):
        return minutes(z["gesamt"])
    a, b = minutes(z.get("vorbereitung")), minutes(z.get("kochen"))
    return a + b if a and b else None


def _name(s):
    return household.strip_leftover(s).lower()


def _eaten(c):
    """(keys that are too close, {key: last day}); a key is the slug or the name in lower case."""
    today = date.today()
    near, last = set(), {}
    names = {r["id"]: (r["slug"], r["name"]) for r in c.execute("SELECT id, slug, name FROM rezept")}
    rows = [(r["datum"], [*names.get(r["rezept_id"], ()), json.loads(r["vorrat"]).get("slug") if r["vorrat"] else "", r["titel"]])
            for r in c.execute("SELECT datum, rezept_id, titel, vorrat FROM plan")]
    rows += [(r["datum"], [r["slug"], r["name"]]) for r in c.execute("SELECT datum, slug, name FROM gegessen")]
    lo, hi = str(today - timedelta(days=1)), str(today + timedelta(days=AHEAD))
    for day, keys in rows:
        keys = {_name(k) for k in keys if k} - {""}
        if lo <= day <= hi:
            near |= keys
        if day <= str(today):
            for k in keys:
                last[k] = max(day, last.get(k, ""))
    return near, last


def _disliked(r, dislikes):
    return any(pantry._same(d, k) for k in [pantry._key(z["name"]) for z in r["zutaten"]] for d in dislikes)


def suggest(dislikes=(), stock=True):
    """dislikes: ingredient names. stock False: the person does not use the pantry, only recipes.
    → {"runden": [[{art: vorrat | schrank | schnell | rezept, slug, name, …}]]}."""
    dislikes = [k for k in (pantry._key(d) for d in dislikes) if k]
    with store.con() as c:
        near, last = _eaten(c)
        frozen = [v for v in freezer.overview(c) if v["frei"] > 0 and v["kategorie"] == "haupt"] if stock else []
    everything = store.all_recipes()
    by_slug, by_name = {r["slug"]: r for r in everything}, {r["name"].lower(): r for r in everything}
    ice = []
    for v in frozen:
        r = by_slug.get(v["recipe_slug"]) or by_name.get(v["name"].lower())
        if {v["name"].lower(), r["slug"] if r else ""} & near or (r and _disliked(r, dislikes)):
            continue
        ice.append({"art": "vorrat", "vorrat_id": v["id"], "frei": v["frei"], "einheit": v["einheit"], "haltbar_bis": v["haltbar_bis"], **_out(r, v["name"])})
    ready = {x["slug"] or x["name"].lower() for x in ice}
    own = [r for r in everything if "Frühstück" not in (r["kategorien"] or []) and not r.get("ganz") and r["slug"] not in ready
           and r["name"].lower() not in ready and not {r["slug"], r["name"].lower()} & near and not _disliked(r, dislikes)]
    ok = {r["slug"]: r for r in own}
    home = [{"art": "schrank", "fehlt": [z["name"] for z in x["fehlt"] + x["knapp"]], **_out(ok[x["slug"]])}
            for x in (pantry.cookable(200)["rezepte"] if stock else []) if x["slug"] in ok and x["quote"] >= AT_HOME and len(x["fehlt"]) + len(x["knapp"]) <= TO_BUY]
    own.sort(key=lambda r: (max(last.get(r["slug"], ""), last.get(r["name"].lower(), "")), -(r["bewertung"] or 0), r["name"].lower()))
    quick = [{"art": "schnell", **_out(r)} for r in own if (r["bewertung"] or 0) >= STARS and (_time(r) or 999) <= QUICK]
    rest = [{"art": "rezept", **_out(r)} for r in sorted(own, key=lambda r: -(r["bewertung"] or 0))]
    return {"runden": _rounds([ice, home, quick], rest)}


def _out(r, name=None):
    if not r:
        return {"slug": "", "name": name, "id": "", "bild": False, "kcal": None, "minuten": None, "bewertung": None}
    return {"slug": r["slug"], "name": name or r["name"], "id": r["id"], "bild": bool(r["bild"]), "kcal": (r["naehrwerte"] or {}).get("kcal"),
            "minuten": _time(r), "bewertung": r["bewertung"]}


def _rounds(kinds, rest):
    used, out = set(), []

    def take(q):
        while q:
            x = q.pop(0)
            k = x["slug"] or x["name"].lower()
            if k not in used:
                used.add(k)
                return x
        return None
    kinds, rest = [list(q) for q in kinds], list(rest)
    while len(out) < ROUNDS:
        row = [x for x in (take(q) for q in kinds) if x]
        while len(row) < 3:  # another own recipe, then whatever is left of the three kinds
            x = take(rest) or next((y for y in (take(q) for q in kinds) if y), None)
            if not x:
                break
            row.append(x)
        if not row:
            break
        out.append(row)
    return out
