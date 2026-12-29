"""Thaw reminder (#111): in the evening one message about what the week plan takes out of the freezer tomorrow.

Household settings thaw_reminder (default on) and thaw_time (default 19:00, local time of the server: TZ), changed by every
member (/api/household/thaw). Without AI, over the channels of notify.py. Each evening is looked at once: what is planned
later brings no second message. The meta key „auftauen“ remembers the day, so a restart sends nothing twice.
The loop also runs the reminder before something expires (expiry.py)."""
import json
import threading
from datetime import datetime, timedelta

import household
import households
import freezer
import notify
import reheat
import store
from store import Error

WINDOW = timedelta(hours=2)  # after a longer standstill the evening is over
RETRY = timedelta(minutes=10)  # no channel could be reached
_wake = threading.Event()


def settings():
    h = household.get()
    return {"on": h["thaw_reminder"], "time": h["thaw_time"], "channels": len(notify.channels())}


def save(b):
    if "time" in b and not household.clock_time(b["time"]):
        raise Error("Ungültige Uhrzeit")
    household.save({k: b[f] for f, k in (("on", "thaw_reminder"), ("time", "thaw_time")) if f in b})
    return settings()


def due(day):
    """What the plan takes out of the freezer on this day: [{name, n, einheit, slug}], without what is eaten or gone."""
    out = {}
    with store.con() as c:
        members = set(households.member_ids())
        for p in c.execute("SELECT id, vorrat FROM plan WHERE vorrat IS NOT NULL AND datum=? ORDER BY id", (str(day),)).fetchall():
            link = json.loads(p["vorrat"])
            row = c.execute("SELECT * FROM vorrat WHERE id=? AND anzahl>0", (link["id"],)).fetchone()
            eaten = c.execute("SELECT user_id, vorrat FROM gegessen WHERE mealplan_id=?", (p["id"],)).fetchall()
            n = link["n"] - sum(json.loads(r["vorrat"])["n"] for r in eaten if r["vorrat"])
            if not row or n <= 0 or (eaten and not members - {r["user_id"] for r in eaten}):
                continue
            x = out.setdefault(row["id"], {"name": row["name"], "n": 0, "einheit": row["einheit"], "slug": row["recipe_slug"] or ""})
            x["n"] = min(row["anzahl"], round(x["n"] + n, 2))
    return list(out.values())


def _microwave(slug):
    """Minutes for one frozen portion as „6:00 min“, only when the recipe says so itself (no estimate)."""
    try:
        i = reheat.info(store.recipe(slug), household.microwave_watt()) if slug else {}
    except Error:  # recipe deleted
        return ""
    return i["gefroren"]["zeit"] + " min" if i.get("gefroren") and not i["geschaetzt"] and not i["kalt"] else ""


def text(items):
    en = household.language() == "en"
    what = ", ".join(f"{x['name']} ({freezer.amount_text(x, en)})" for x in items)
    if len(items) == 1:
        out = f"Tomorrow from the freezer: {what}. Move it to the fridge now." if en else f"Morgen aus dem Gefrierschrank: {what}. Leg es jetzt in den Kühlschrank."
    else:
        out = f"Tomorrow from the freezer: {what}. Move them to the fridge now." if en else f"Morgen aus dem Gefrierschrank: {what}. Leg alles jetzt in den Kühlschrank."
    times = [(x["name"], m) for x in items for m in [_microwave(x["slug"])] if m]
    if times:
        t = times[0][1] if len(items) == 1 else ", ".join(f"{n} {m}" for n, m in times)
        out += (f"\nOr microwave from frozen, per serving: {t}" if en else f"\nOder gefroren in die Mikrowelle, pro Portion: {t}")
    return out


def _state(value=None):
    with store.con() as c:
        if value is not None:
            c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('auftauen',?)", (json.dumps(value),))
            return value
        r = c.execute("SELECT value FROM meta WHERE key='auftauen'").fetchone()
    return json.loads(r["value"]) if r else {}


def tick(now=None):
    """Once a minute for the current household. → the text that went out, or None."""
    now = now or datetime.now()
    h = household.get()
    if not h["thaw_reminder"]:
        return None
    start = now.replace(hour=int(h["thaw_time"][:2]), minute=int(h["thaw_time"][3:]), second=0, microsecond=0)
    st, today = _state(), str(now.date())
    if not start <= now < start + WINDOW or st.get("tag") == today or now.isoformat() < st.get("wieder", "") or not notify.channels():
        return None
    _state({"tag": today})  # first, so nothing goes out twice
    items = due(now.date() + timedelta(days=1))
    if not items:
        return None
    msg = text(items)
    r = notify.send(msg, "Kombüse", view="week")
    if not r["sent"]:
        print(f"Thaw reminder: {r['errors']}", flush=True)
        _state({"wieder": (now + RETRY).isoformat()})
        return None
    return msg


def _loop():
    import expiry  # late import: expiry imports thaw
    while True:
        _wake.wait(60)
        try:
            hids = households.ids()
        except Exception:  # noqa: BLE001  e.g. while a backup is imported
            continue
        for hid in hids:
            for name, run in (("Thaw", tick), ("Expiry", expiry.tick)):
                try:
                    with store.in_household(hid):
                        run()
                except Exception as e:  # noqa: BLE001  one household or reminder must not stop the others
                    print(f"{name} reminder (household {hid}): {e}", flush=True)


def start():
    threading.Thread(target=_loop, daemon=True, name="thaw").start()
