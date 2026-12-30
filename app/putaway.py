"""Putting the shopping away (#114): one view for three sources, always confirmed by the household before anything is booked.

- liste: what was ticked on the shopping list. Without Bring a tick means bought, with Bring „I have it“ (then it starts as „not put away“)
- bring: fresh and frozen things ticked off in Bring (unterwegs.gekauft, pantry.check_purchases); shelf-stable ones go to the cupboard
  without asking, as before
- bon: what the AI read from the photo of a receipt (job photo with art „bon“), kept in meta „kassenzettel“ until it is confirmed.
  Prices are never read. bon_text remembers what a line of a receipt means, so it is asked only once.
Everything is one booking of pantry.py; undoing it also brings back the lines of the list."""
import json
import re
import time
from datetime import date, datetime, timedelta, timezone

import household
import pantry
import places
import store
from store import Error

SOURCES = ("liste", "bring", "bon")
MAX_LINES = 120


def init():
    with store.con() as c:
        c.execute("CREATE TABLE IF NOT EXISTS bon_text (text TEXT PRIMARY KEY COLLATE NOCASE, name TEXT NOT NULL, kategorie TEXT NOT NULL DEFAULT '')")


def _receipt(c):
    r = c.execute("SELECT value FROM meta WHERE key='kassenzettel'").fetchone()
    return (json.loads(r["value"]) or []) if r else []


def _set_receipt(c, lines):
    c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('kassenzettel',?)", (json.dumps(lines, ensure_ascii=False),))


def _line(c, iid, name, amount, unit, cat, why="", **more):
    """why: hatte = perhaps not bought, gebucht = put away already, unbekannt = no idea where it goes."""
    place = places.guess(c, name, cat)
    if not place:  # where it lies already
        r = c.execute("SELECT ort FROM schrank WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        place = r["ort"] if r else ""
    return {"id": iid, "name": name, "menge": amount, "einheit": unit, "kategorie": cat, "ort": "" if why else place, "vorschlag": place or "schrank",
            "grund": why or ("" if place else "unbekannt"), "haltbar": {p: places.until(name, cat, p) for p in places.PLACES}, **more}


def _booked(c):
    """Names put away in the last three days through Bring, the list or the scanner, not through another receipt."""
    since = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    more = lambda x: x["neu"] and (not x["alt"] or (x["neu"]["menge"] or 0) > (x["alt"]["menge"] or 0))  # noqa: E731  not „pack is empty“
    return {x["neu"]["name"].lower() for r in c.execute("SELECT aenderungen, weg FROM schrank_buchung WHERE art IN ('kauf', 'einraeumen', 'scan') AND rueckgaengig=0 AND am>=?", (since,))
            if "bon" not in json.loads(r["weg"] or "{}") for x in json.loads(r["aenderungen"]) if more(x)}


def overview():
    import shopping  # late import: shopping imports pantry
    bring = bool(shopping.configured()["bring"])
    with store.con() as c:
        ticked = [r for r in c.execute("SELECT * FROM einkauf WHERE checked=1 ORDER BY kategorie, name COLLATE NOCASE")]
        lines = []
        for r in ticked:
            if r["schrank"] and not r["manuell"]:
                continue  # was at home already
            have, _ = pantry.stock_for(c, r["name"], r["einheit"])
            there = have is None or bool(r["menge"]) and have >= r["menge"] * store.base_unit(r["einheit"], r["name"])[1] - 1e-6
            lines.append(_line(c, r["id"], r["name"], r["menge"], r["einheit"], r["kategorie"], "hatte" if bring or there else ""))
        sent = [_line(c, r["id"], r["name"], r["menge"], r["einheit"], store.category(r["name"]))
                for r in c.execute("SELECT * FROM unterwegs WHERE gekauft IS NOT NULL ORDER BY name")]
        booked = _booked(c)
        receipt = [_line(c, x["id"], x["name"], x["menge"], x["einheit"], x["kategorie"], "gebucht" if x["name"].lower() in booked else "",
                         text=x["text"], sicher=x["sicher"]) for x in _receipt(c)]
    return {"liste": lines, "liste_weg": [r["id"] for r in ticked], "bring": sent, "bon": receipt, "mit_bring": bring}


def waiting():
    """For the start page: how much waits to be put away."""
    with store.con() as c:
        return {"bring": c.execute("SELECT COUNT(*) FROM unterwegs WHERE gekauft IS NOT NULL").fetchone()[0], "bon": len(_receipt(c))}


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


def _clean(x):
    name = re.sub(r"\s+", " ", str(x.get("name") or "")).strip()[:120]
    place = str(x.get("ort") or "")
    if not name:
        raise Error("Name fehlt")
    if place and place not in places.PLACES:
        raise Error("Ungültiger Wert: ort")
    cat = str(x.get("kategorie") or "")[:60] or store.category(name)
    until, rough = (x["haltbar_bis"], bool(x.get("ca"))) if "haltbar_bis" in x else (places.until(name, cat, place), True)
    try:
        iid = int(x.get("id") or 0)
    except (TypeError, ValueError):
        iid = 0
    return {"id": iid, "name": name, "menge": _amount(x.get("menge")), "einheit": store.unit(str(x.get("einheit") or "")[:20]), "kategorie": cat, "ort": place,
            "haltbar_bis": pantry.day(until), "ca": rough, "text": re.sub(r"\s+", " ", str(x.get("text") or "")).strip()[:120]}


def put_away(b):
    """{quelle, posten: [{id, name, menge, einheit, kategorie, ort ('' = not), haltbar_bis, ca, text}], weg: [ids of the list], nr}.
    Lines that somebody else has put away meanwhile are skipped. nr makes a repeat harmless."""
    source = b.get("quelle")
    if source not in SOURCES:
        raise Error("Ungültiger Wert: quelle")
    if not isinstance(b.get("posten"), list) or len(b["posten"]) > MAX_LINES or not all(isinstance(x, dict) for x in b["posten"]):
        raise Error("Ungültiger Wert: posten")
    lines, once = [_clean(x) for x in b["posten"]], f"einraeumen:{str(b.get('nr') or '')[:60]}" if b.get("nr") else None
    with store.lock, store.con() as c:
        c.execute("BEGIN IMMEDIATE")
        if once and c.execute("SELECT 1 FROM schrank_buchung WHERE schluessel=?", (once,)).fetchone():
            return {"ok": True, "buchung": None, "anzahl": 0}
        receipt = _receipt(c)
        open_ids = {x["id"] for x in receipt} if source == "bon" else {r["id"] for r in c.execute(
            "SELECT id FROM einkauf WHERE checked=1" if source == "liste" else "SELECT id FROM unterwegs WHERE gekauft IS NOT NULL")}
        lines = [x for x in lines if x["id"] in open_ids]
        log, names, read = [], [], {x["id"]: x["name"] for x in receipt} if source == "bon" else {}
        for x in lines:
            if x["kategorie"] not in ("", "Sonstiges"):
                c.execute("""INSERT INTO zutat(name, kategorie) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET kategorie=excluded.kategorie
                             WHERE kategorie='Sonstiges'""", (x["name"], x["kategorie"]))
            if x["text"] and (x["ort"] or x["name"] != read.get(x["id"])):  # answered, not just left alone
                c.execute("INSERT OR REPLACE INTO bon_text(text, name, kategorie) VALUES(?,?,?)", (x["text"], x["name"], x["kategorie"]))
            if not x["ort"]:
                continue
            places.learn(c, x["name"], x["ort"], x["kategorie"])
            n, unit = pantry._pack_in_grams(c, x["name"], x["menge"], x["einheit"])
            row = {"name": x["name"], "einheit": unit, "kategorie": x["kategorie"], "notiz": ""}
            log += pantry._apply(c, [pantry._into(c, row, x["ort"], n, x["haltbar_bis"], x["ca"])])  # one by one: the next may add to it
            names.append(x["name"])
        gone = {"einkauf": [], "unterwegs": []}
        ids, bought = {x["id"] for x in lines}, {x["name"].lower() for x in lines}
        also = {int(i) for i in b.get("weg") or [] if str(i).isdigit()} if source == "liste" else set()
        for r in c.execute("SELECT * FROM einkauf").fetchall():
            if source == "liste" and r["checked"] and r["id"] in ids | also or source == "bon" and r["name"].lower() in bought:
                gone["einkauf"].append(dict(r))
        for r in c.execute("SELECT * FROM unterwegs").fetchall():
            if source == "bring" and r["id"] in ids or source == "bon" and r["name"].lower() in bought:
                gone["unterwegs"].append(dict(r))
        for table, rows in gone.items():
            c.executemany(f"DELETE FROM {table} WHERE id=?", [(r["id"],) for r in rows])
        if source == "bon":
            gone["bon"] = [x for x in receipt if x["id"] in ids]
            _set_receipt(c, [x for x in receipt if x["id"] not in ids])
        if not log and not any(gone.values()):
            return {"ok": True, "buchung": None, "anzahl": 0}
        text = "Eingeräumt: " + (", ".join(names[:8]) + (" …" if len(names) > 8 else "") if names else "–")
        bid = pantry._log(c, "einraeumen", text, log, once, gone)
    return {"ok": True, "buchung": bid, "anzahl": len(names)}


def bring_back(c, gone):
    """Undo of a booking: the lines come back under their old ids (ticks waiting offline refer to them)."""
    for table in ("einkauf", "unterwegs"):
        for r in gone.get(table) or []:
            c.execute(f"INSERT OR IGNORE INTO {table}({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))
    if gone.get("bon"):
        there = _receipt(c)
        _set_receipt(c, there + [x for x in gone["bon"] if x["id"] not in {y["id"] for y in there}])


def drop(b):
    """Not put away: {quelle: bring | bon, nie: do not ask again after shopping with Bring}."""
    if b.get("nie"):
        household.save({"putaway_ask": False})
    with store.lock, store.con() as c:
        if b.get("quelle") == "bring":
            c.execute("DELETE FROM unterwegs WHERE gekauft IS NOT NULL")
        elif b.get("quelle") == "bon":
            _set_receipt(c, [])
    return {"ok": True}


# ---------- receipt ----------
def known_names():
    """Names the AI should use if they fit, so that nothing is there twice under two names."""
    with store.con() as c:
        out = [r["name"] for t in ("unterwegs", "einkauf", "schrank") for r in c.execute(f"SELECT name FROM {t} ORDER BY id DESC LIMIT 80")]
        return list(dict.fromkeys(out + [r["name"] for r in c.execute("SELECT name FROM bon_text ORDER BY name LIMIT 80")]))[:200]


def add_receipt(lines):
    """From the AI: [{text, name, menge, einheit, kategorie, sicher}]. They wait for the household, next to those of an earlier receipt."""
    if not isinstance(lines, list) or not lines or not all(isinstance(x, dict) for x in lines):
        raise Error("Ungültiger Wert: posten")
    with store.lock, store.con() as c:
        there = _receipt(c)
        nr = max([int(time.time() * 1000)] + [x["id"] for x in there])  # never the id of an earlier receipt: somebody may still have that one open
        cats = {r["kategorie"] for r in c.execute("SELECT DISTINCT kategorie FROM zutat")}
        for x in lines[:MAX_LINES - len(there)]:
            text = re.sub(r"\s+", " ", str(x.get("text") or "")).strip()[:120]
            name = re.sub(r"\s+", " ", str(x.get("name") or "")).strip()[:120] or text
            if not name:
                continue
            k = c.execute("SELECT * FROM bon_text WHERE text=?", (text,)).fetchone() if text else None
            r = c.execute("SELECT name, kategorie FROM zutat WHERE name=? COLLATE NOCASE", (k["name"] if k else name,)).fetchone()
            cat = (k["kategorie"] if k else "") or (r["kategorie"] if r and r["kategorie"] != "Sonstiges" else "") or (x.get("kategorie") if x.get("kategorie") in cats else "") or "Sonstiges"
            try:
                n = _amount(x.get("menge"))
            except Error:
                n = None
            nr += 1
            there.append({"id": nr, "text": text, "name": k["name"] if k else r["name"] if r else name, "menge": n, "einheit": store.unit(str(x.get("einheit") or "")[:20]),
                          "kategorie": cat, "sicher": bool(k) or x.get("sicher") is not False, "am": str(date.today())})
        _set_receipt(c, there)
    return len(there)
