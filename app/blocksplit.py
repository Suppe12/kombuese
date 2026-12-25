"""Frozen blocks: which part of a recipe goes into the silicone mould (pure functions, used by store.py and blocks.py).

The recipe field `bloecke` says it once per recipe, written by the AI job "blocks" or by hand (⚙️ nothing else fills it):
  {"eignung": "gut" | "mittel" | "nein",       does the dish part freeze well
   "grund": "one sentence",
   "name": "Bolognese-Sauce",                  the dish part, "" = the whole recipe with its name
   "ml": 900,                                  cooked volume of the dish part of the WHOLE recipe
   "beilage": "nudeln" | "reis" | "pueree" | "",   side dish that belongs to it
   "beilage_zutaten": ["Spaghetti"],           names of the side's ingredients in the recipe (not part of the dish)
   "hand": true}                               checked by the household, the AI leaves it alone
Without the field guess() gives a starting point for the form, never more than a proposal ("geschaetzt")."""
import re

FITS = ("gut", "mittel", "nein")
NW = ("kcal", "protein", "kh", "fett")
# side dishes: raw weight for one serving, cooked ml per raw gram, nutrients per raw gram
SIDES = {
    "reis": {"g": 75, "ml": 3.0, "kcal": 3.5, "protein": .075, "kh": .78, "fett": .01, "schritt": 25},
    "nudeln": {"g": 125, "ml": 3.0, "kcal": 3.55, "protein": .125, "kh": .71, "fett": .015, "schritt": 25},
    "pueree": {"g": 250, "ml": 1.1, "kcal": .95, "protein": .02, "kh": .14, "fett": .035, "schritt": 50},
}
SIDE_WORDS = (("nudeln", re.compile(r"nudel|spag(h)?etti|\bpasta\b|penne|fusilli|rigatoni|tagliatelle|linguine|makkaroni|macaroni|noodle|farfalle|orzo|spätzle", re.I)),
              ("reis", re.compile(r"\breis\b|(?:basmati|jasmin|natur|langkorn|vollkorn)\s?-?reis|\brice\b", re.I)))
NOT_SIDE = re.compile(r"nudelwasser|pasta water|reis(?:essig|wein|papier|mehl|nudel)|rice (?:vinegar|wine|paper|flour)", re.I)
BAD = re.compile(r"salat|salad|bowl|wrap|burger|pizza|pancake|pfannkuchen|oats|porridge|müsli|muesli|smoothie|sandwich|toast|kuchen|cake|brot\b|bread|muffin|waffel|waffle|auflauf|gratin|lasagn|überbacken|casserole|\bbaked?\b|\bpie\b|one[- ]pot", re.I)
# grams (about the same in ml) of one piece, spoon or can
UNIT_G = {"kg": 1000, "g": 1, "ml": 1, "l": 1000, "el": 13, "tl": 4, "dose": 400, "packung": 250, "becher": 200, "glas": 300, "bund": 40,
          "zehe": 4, "packungen": 250, "gläser": 300, "prise": 0, "stange": 120, "handvoll": 30, "tasse": 200, "tbsp": 13, "tsp": 4, "can": 400, "cup": 200, "clove": 4, "pack": 250}
PIECE_G = (("zwiebel|onion", 100), ("möhre|karotte|carrot", 80), ("paprika|pepper", 160), ("knoblauch|garlic", 4), ("kartoffel|potato", 120),
           ("zucchini|courgette", 220), ("tomate|tomato", 90), ("brokkoli|broccoli|blumenkohl|cauliflower", 450), ("lauch|porree|leek", 150),
           ("ei\\b|eier|egg", 55), ("limette|zitrone|lime|lemon", 30), ("lorbeer|bay|chili", 3))


def _s(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _num(v):
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        return 0.0
    return x if x == x and abs(x) != float("inf") else 0.0


def normalize(d):
    """The field cleaned; {} = not set."""
    if not isinstance(d, dict) or d.get("eignung") not in FITS:
        return {}
    ml = round(min(max(_num(d.get("ml")), 0), 30000))
    side = d.get("beilage") if d.get("beilage") in SIDES else ""
    names = d.get("beilage_zutaten") if isinstance(d.get("beilage_zutaten"), list) else []
    if ml < 50 and d["eignung"] != "nein":
        return {}
    return {"eignung": d["eignung"], "grund": _s(d.get("grund"), 240), "name": _s(d.get("name"), 80), "ml": ml, "beilage": side,
            "beilage_zutaten": [_s(x, 120) for x in names if isinstance(x, str) and _s(x, 120)][:6] if side else [],
            **({"hand": True} if d.get("hand") is True else {})}


def grams(z):
    """Rough weight of an ingredient line in g, None = not known."""
    q, unit, name = _num(z.get("menge")), str(z.get("einheit") or "").strip().lower().rstrip("."), str(z.get("name") or "")
    if not q:
        return 0
    for k in (unit, unit.rstrip("s"), unit.rstrip("n")):
        if k in UNIT_G:
            return q * UNIT_G[k]
    for rx, g in PIECE_G:
        if re.search(rx, name, re.I):
            return q * g
    return q * 60 if unit in ("", "stück", "piece") else None


def guess(r):
    """A starting point from the ingredients (no AI)."""
    side, side_names, total = "", [], 0.0
    for z in r.get("zutaten") or []:
        name = z.get("name") or ""
        hit = "" if NOT_SIDE.search(name) else next((k for k, rx in SIDE_WORDS if rx.search(name)), "")
        g = grams(z) or 0
        if hit and (not side or side == hit) and g >= 40:
            side = hit
            side_names.append(name)
        else:
            total += g
    cats = [str(x).lower() for x in r.get("kategorien") or []]
    bad = bool(BAD.search(r.get("name") or "")) or "frühstück" in cats
    return {"eignung": "nein" if bad else "gut", "grund": "", "name": "", "ml": max(200, round(total * .95 / 50) * 50), "beilage": side,
            "beilage_zutaten": side_names, "geschaetzt": True}


def info(r):
    """What planning needs: the field (or the guess), raw weight of the side in the recipe and the nutrients of the dish part."""
    d = dict(normalize(r.get("bloecke")) or guess(r))
    names = {x.lower() for x in d["beilage_zutaten"]}
    side_g = sum((grams(z) or 0) for z in r.get("zutaten") or [] if (z.get("name") or "").lower() in names) if d["beilage"] else 0
    d["beilage_g"] = round(side_g)
    n, por = r.get("naehrwerte") or {}, _num(r.get("portionen")) or 1
    if not n.get("kcal"):
        d["nw"] = None
        return d
    side = SIDES.get(d["beilage"]) or {}
    nw = {}
    for k in NW:
        whole = _num(n.get(k)) * por
        # figures of recipes are estimates: the dish keeps at least a third even if they and the side do not add up
        nw[k] = round(max(whole - side_g * side.get(k, 0), whole / 3 if k == "kcal" else 0), 1)
    d["nw"] = nw
    return d
