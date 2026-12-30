"""Household settings (Settings → Household): the household language and a description.

language     language of recipes, suggestions and AI runs ("de" or "en"); also the starting language of the app on
             new devices (each device can still switch under Settings). New recipes are stored with it.
description  free text for the AI runs: people, office days, shopping and prep day, kitchen equipment …
people       number of people the household cooks for (servings); null = the number of members (households.py)
microwave_watt  power of the household's microwave: reheating times are converted to it (reheat.py), default 800
thaw_reminder, thaw_time  message in the evening about tomorrow's meals from the freezer (thaw.py), default on at 19:00
stock_check  days between two looks into fridge, cupboard and freezer (stockcheck.py), 0 = never
putaway_ask  ask where fresh things go after shopping with Bring (putaway.py), default on
expiry_reminder, expiry_days, expiry_time  message before something in the pantry expires (expiry.py), default on, 14 days
             before, at 10:00. expiry_days also decides what the app marks as „soon“

Stored as JSON in the meta table (key "household") of each household. Older versions kept language and description in
Settings → AI and are taken over from there.
"""
import json
import re

import store

LANGS = ("de", "en")
THAW_TIME = "19:00"
EXPIRY_TIME, EXPIRY_DAYS = "10:00", 14
STOCK_CHECK = {"kuehl": 7, "schrank": 90, "tk": 90}  # days
NAMES = {"de": "German", "en": "English"}
LEFTOVER = {"de": "Rest", "en": "Leftovers"}  # title prefix of leftover entries in the plan ("Rest: Chili")


def _load():
    with store.con() as c:
        r = c.execute("SELECT value FROM meta WHERE key='household'").fetchone()
    return json.loads(r["value"]) if r else None


def init():
    if _load() is not None:
        return
    old = {}
    try:  # settings from Settings → AI (2.2)
        import ai
        s = ai.stored()
        old = {"language": s.get("language") or "", "description": s.get("household") or ""}
    except Exception:  # noqa: BLE001
        pass
    with store.con() as c:  # an installation with older recipes is German (the app was German only)
        has_recipes = c.execute("SELECT 1 FROM rezept LIMIT 1").fetchone() is not None
    lang = old.get("language") if old.get("language") in LANGS else ("de" if has_recipes else "en")
    save({"language": lang, "description": old.get("description") or ""})


def get():  # read every time: admin.py demo or a restore may change it from another process
    h = _load() or {}
    return {"language": h.get("language") if h.get("language") in LANGS else "en",
            "description": str(h.get("description") or ""), "people": _people(h.get("people")),
            "microwave_watt": _watt(h.get("microwave_watt")),
            "thaw_reminder": h.get("thaw_reminder") is not False, "thaw_time": clock_time(h.get("thaw_time")) or THAW_TIME,
            "expiry_reminder": h.get("expiry_reminder") is not False, "expiry_time": clock_time(h.get("expiry_time")) or EXPIRY_TIME,
            "putaway_ask": h.get("putaway_ask") is not False,
            "stock_check": {**STOCK_CHECK, **{k: v for k, v in (h.get("stock_check") or {}).items() if k in STOCK_CHECK and lead_days(v) is not None}},
            "expiry_days": EXPIRY_DAYS if lead_days(h.get("expiry_days")) is None else h["expiry_days"],
            "pool": h.get("pool") is not False}  # takes part in the recipe pool when the operator switched it on (#71)


def _people(v):
    try:
        return max(1, min(30, int(v))) if v not in (None, "", 0, "0") else None
    except (TypeError, ValueError):
        return None


def clock_time(v):
    """„19:00“ or None."""
    return v if isinstance(v, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", v) else None


def lead_days(v):
    """0 to 365 days or None."""
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 365 else None


def _watt(v):
    import reheat
    return reheat._watt(v) if v not in (None, "") else reheat.DEFAULT_WATT


def microwave_watt():
    return get()["microwave_watt"]


def language():
    return get()["language"]


def save(b):
    h = get() if _load() is not None else {"language": "en", "description": "", "people": None}
    if b.get("language") in LANGS:
        h["language"] = b["language"]
    if "description" in b:
        h["description"] = str(b["description"] or "").strip()[:3000]
    if "people" in b:
        h["people"] = _people(b["people"])
    if "microwave_watt" in b:
        h["microwave_watt"] = _watt(b["microwave_watt"])
    if "thaw_reminder" in b:
        h["thaw_reminder"] = b["thaw_reminder"] is not False
    if clock_time(b.get("thaw_time")):
        h["thaw_time"] = b["thaw_time"]
    if "expiry_reminder" in b:
        h["expiry_reminder"] = b["expiry_reminder"] is not False
    if clock_time(b.get("expiry_time")):
        h["expiry_time"] = b["expiry_time"]
    if lead_days(b.get("expiry_days")) is not None:
        h["expiry_days"] = b["expiry_days"]
    if "putaway_ask" in b:
        h["putaway_ask"] = b["putaway_ask"] is not False
    if isinstance(b.get("stock_check"), dict):
        h["stock_check"] = {k: v for k, v in b["stock_check"].items() if k in STOCK_CHECK and lead_days(v) is not None}
    if "pool" in b:
        h["pool"] = b["pool"] is not False
    with store.con() as c:
        c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('household',?)", (json.dumps(h, ensure_ascii=False),))
    return get()


def leftover_prefix(lang=None):
    return LEFTOVER.get(lang or language(), "Rest")


def strip_leftover(title):
    """'Rest: Chili (eingefroren)' / 'Leftovers: Chili' → 'Chili'."""
    t = re.sub(r"^(?:rest|reste|leftovers?)\s*:\s*", "", str(title or "").strip(), flags=re.I)
    return re.sub(r"\s*\((?:eingefroren|frozen)\)\s*$", "", t, flags=re.I).strip()
