"""Best before (#113): what in the pantry runs out, for the start page and one message in advance.

items() collects the packs in the cupboard (pantry.py), the freezer and the frozen blocks. Household settings expiry_reminder
(default on), expiry_days (default 14) and expiry_time (default 10:00, local time of the server: TZ), changed by every member
(/api/household/expiry). Without AI, over the channels of notify.py, from the loop of thaw.py. Each pack is reported once: the
meta key „haltbarkeit“ remembers which, so a restart sends nothing twice and a missed day is made up for."""
import json
from datetime import date, datetime

import household
import notify
import pantry
import places
import stockcheck
import store
import thaw
from store import Error

MAX_NAMES = 10  # in one message


def settings():
    h = household.get()
    return {"on": h["expiry_reminder"], "days": h["expiry_days"], "time": h["expiry_time"], "channels": len(notify.channels()),
            "ask": h["putaway_ask"], "check": h["stock_check"]}


def save(b):
    if "time" in b and not household.clock_time(b["time"]):
        raise Error("Ungültige Uhrzeit")
    if "days" in b and household.lead_days(b["days"]) is None:
        raise Error("Ungültiger Wert: days")
    household.save({k: b[f] for f, k in (("on", "expiry_reminder"), ("days", "expiry_days"), ("time", "expiry_time"), ("ask", "putaway_ask")) if f in b})
    if "check" in b:
        stockcheck.save(b["check"])
    return settings()


def items(today=None):
    """Everything with a date, the earliest first: [{quelle: schrank | vorrat | block, ort: kuehl | schrank | tk, id, name, menge,
    einheit, haltbar_bis, ca, tage}]. tage: days left, negative = expired. ca: the date is only estimated."""
    today, out = today or date.today(), []

    def take(source, r, n, unit, until, place="tk", rough=False):
        try:
            days = (date.fromisoformat(until) - today).days
        except (TypeError, ValueError):
            return
        out.append({"quelle": source, "ort": place, "ca": rough, "id": r["id"], "name": r["name"], "menge": n, "einheit": unit, "haltbar_bis": until, "tage": days})
    with store.con() as c:
        for r in c.execute("SELECT * FROM schrank"):
            for d, n in json.loads(r["mhd"] or "[]"):
                take("schrank", r, n, r["einheit"], d, r["ort"], d in json.loads(r["ca"]))
        for r in c.execute("SELECT * FROM vorrat WHERE anzahl > 0"):
            take("vorrat", r, r["anzahl"], r["einheit"], r["haltbar_bis"])
        for r in c.execute("SELECT * FROM block WHERE n > 0"):
            take("block", r, r["n"], "", r["haltbar_bis"])
    return sorted(out, key=lambda x: (x["haltbar_bis"], x["name"].lower()))


def soon(today=None):
    """For the start page: expired, within the lead time (tage, in the fridge tage_kuehl), or this month. bald: not only this month."""
    today = today or date.today()
    days = household.get()["expiry_days"]
    found = [{**x, "bald": x["tage"] <= places.lead(x["ort"], days)} for x in items(today)]
    return {"tage": days, "tage_kuehl": places.lead("kuehl", days),
            "posten": [x for x in found if x["bald"] or x["ort"] != "kuehl" and x["haltbar_bis"][:7] == str(today)[:7]]}


def _day(iso, today, en):
    y, m, d = iso.split("-")
    year = y if abs((date.fromisoformat(iso) - today).days) >= 180 else ""  # only when it is not clear
    if en:
        return f"{int(d)} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(m) - 1]} {year}".strip()
    return f"{int(d)}.{int(m)}.{year}"


def text(found, today):
    en = household.language() == "en"
    where = {"schrank": "", "kuehl": "fridge, " if en else "Kühlschrank, ", "tk": "freezer, " if en else "Gefrierschrank, ", "block": "blocks, " if en else "Blöcke, "}
    names = [f"{x['name']} ({where['block' if x['quelle'] == 'block' else x['ort']]}{'until' if en else 'bis'} {'ca. ' if x['ca'] else ''}{_day(x['haltbar_bis'], today, en)})" for x in found[:MAX_NAMES]]
    more = len(found) - len(names)
    out = ("Use up soon: " if en else "Läuft bald ab: ") + ", ".join(names)
    return out + ((f" and {more} more" if en else f" und {more} weitere") if more else "") + "."


def _state(value=None):
    with store.con() as c:
        if value is not None:
            c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('haltbarkeit',?)", (json.dumps(value),))
            return value
        r = c.execute("SELECT value FROM meta WHERE key='haltbarkeit'").fetchone()
    return json.loads(r["value"]) if r else {}


def tick(now=None):
    """Once a minute for the current household. → the text that went out, or None."""
    now = now or datetime.now()
    h = household.get()
    if not h["expiry_reminder"]:
        return None
    start = now.replace(hour=int(h["expiry_time"][:2]), minute=int(h["expiry_time"][3:]), second=0, microsecond=0)
    st, today = _state(), now.date()
    if not start <= now < start + thaw.WINDOW or st.get("tag") == str(today) or now.isoformat() < st.get("wieder", "") or not notify.channels():
        return None
    key = lambda x: f"{x['quelle']}{x['id']}:{x['haltbar_bis']}"  # noqa: E731  a new date is reported again
    everything = items(today)
    done = set(st.get("gemeldet") or []) & {key(x) for x in everything}  # forget what is gone
    found = [x for x in everything if 0 <= x["tage"] <= places.lead(x["ort"], h["expiry_days"]) and key(x) not in done]
    _state({"tag": str(today), "gemeldet": sorted(done | {key(x) for x in found})})  # first, so nothing goes out twice
    if not found:
        return None
    msg = text(found, today)
    r = notify.send(msg, "Kombüse", view="home")
    if not r["sent"]:
        print(f"Expiry reminder: {r['errors']}", flush=True)
        _state({"wieder": (now + thaw.RETRY).isoformat(), "gemeldet": sorted(done)})
        return None
    return msg
