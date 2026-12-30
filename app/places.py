"""Where an ingredient belongs at home and how long it roughly keeps there (#114).

Places (schrank.ort): kuehl = fridge, schrank = cupboard, tk = freezer; '' = not put away at all (washing-up liquid).
The guess comes from what the household chose before (table zutat_ort), then the name, then the category of the lexicon.
The days are cautious rules of thumb for bought, unopened food. They are only a suggestion: the app marks such a date as „ca.“."""
import re
from datetime import date, timedelta

import store

PLACES = ("kuehl", "schrank", "tk")
FRIDGE_LEAD = 2
CUPBOARD = {"Gewürze", "Würzmittel & Saucen", "Getreide", "Konserven", "Backzutaten", "Snacks", "Alkohol", "Süßigkeiten", "Öle",
            "Getränke", "Backwaren"}
FRIDGE = {"Milchprodukte", "Fleisch", "Fleischprodukte", "Meeresfrüchte", "Obst & Gemüse", "Pflanzliche Ersatzprodukte"}
_FROZEN = re.compile(r"\b(tk|tiefk\w*|gefroren\w*|frozen)\b|eiscreme|speiseeis|ice cream|eiswürfel", re.I)
# exceptions by name, the first hit wins: (words, place)
_NAMES = (
    (r"kondensmilch|condensed milk|h-milch|kokosmilch|kokoscreme|coconut|hefeflocken|ghee|röstzwiebel|rosine|raisin|dattel|datteln?|dates?\b|getrocknet|dried|aus der dose|canned", "schrank"),
    (r"kartoffel|potato|zwiebel(?!.*(frühling|lauch))|onion|schalotte|shallot|knoblauch|garlic|banane|banana|ananas|pineapple|kürbis|pumpkin|avocado|tomate|tomato|zitrone\b|lemon\b|limette\b|lime\b|orange\b|mandarine|mango|kokosnuss|melone|melon", "schrank"),
    (r"frische hefe|fresh yeast|blätterteig|pizzateig|filoteig|mürbeteig|puff pastry|pizza dough|gnocchi|tortellini|ravioli|maultasche|schupfnudel|spätzle|hummus|frische", "kuehl"),
)
# days in the fridge and in the freezer, the first hit wins: (words, fridge, freezer)
_DAYS = (
    (r"hack|mett|mince|ground (beef|pork|meat|turkey)|leber|liver|brät", 1, 90),
    (r"hähnchen|huhn|hühn|pute|geflügel|chicken|turkey|ente\b|duck", 2, 240),
    (r"räucherlachs|smoked salmon", 10, 60),
    (r"salami|chorizo|speck|bacon|pancetta|schinken|ham\b|wurst|sausage|wiener", 10, 60),
    (r"kräuter|basilikum|petersilie|koriander|minze|dill|schnittlauch|basil|parsley|cilantro|mint|chives", 5, 240),
    (r"salat|rucola|spinat|sprosse|lettuce|spinach|sprouts|beere|berry|berries|pilz|champignon|mushroom", 4, 240),
    (r"blumenkohl|rosenkohl|cauliflower|brussels sprout|bärlauch|wild garlic", 5, 300),
    (r"karotte|möhre|carrot|sellerie|celery|kohl|cabbage|rote bete|beet|pastinake|lauch|leek|apfel|apple", 21, 300),
    (r"butter(?!milch|milk|käse|nut|squash)|margarine", 45, 210),
    (r"parmesan|bergkäse|hartkäse|emmentaler|gruy", 40, 120),
    (r"feta|halloumi|mozzarella|frischkäse|cream cheese|mascarpone|ricotta|hüttenkäse|cottage", 14, 60),
    (r"käse|cheese|gouda|cheddar", 21, 90),
    (r"joghurt|yog|skyr|quark|schmand|crème|creme|saure sahne|sour cream|kefir", 14, 60),
    (r"\bei\b|\beier\b|\beggs?\b", 21, 240),
    (r"milch|milk|sahne|cream", 7, 60),
    (r"tofu|tempeh|seitan", 14, 120),
    (r"teig|dough|gnocchi|tortellini|ravioli|maultasche|schupfnudel|spätzle", 14, 90),
    (r"brot|brötchen|baguette|toast|bread|rolls?\b", 6, 60),
)
_CATEGORY_DAYS = {"Fleisch": (3, 180), "Fleischprodukte": (10, 60), "Meeresfrüchte": (1, 90), "Milchprodukte": (10, 60), "Obst & Gemüse": (7, 300),
                  "Pflanzliche Ersatzprodukte": (14, 90), "Backwaren": (7, 60), "Tiefkühlware": (2, 300)}
SHORT = {"Fleisch", "Meeresfrüchte"}  # once thawed: use the next day


def init():
    with store.con() as c:
        c.execute("CREATE TABLE IF NOT EXISTS zutat_ort (name TEXT PRIMARY KEY COLLATE NOCASE, ort TEXT NOT NULL)")


def learn(c, name, place, cat):
    """The household keeps it somewhere else than we thought: remembered. Not a habit: freezing something once, or thawing frozen goods."""
    before, learned = guess(c, name, cat), c.execute("SELECT 1 FROM zutat_ort WHERE name=?", (name,)).fetchone()
    if place in PLACES and place != before and (not before or place != "tk" and (learned or before != "tk")):
        c.execute("INSERT OR REPLACE INTO zutat_ort(name, ort) VALUES(?,?)", (name, place))


def guess(c, name, cat=None):
    """kuehl | schrank | tk, or '' = nothing we would put away."""
    r = c.execute("SELECT ort FROM zutat_ort WHERE name=?", (name,)).fetchone()
    if r:
        return r["ort"]
    if cat is None:
        r = c.execute("SELECT kategorie FROM zutat WHERE name=?", (name,)).fetchone()
        cat = r["kategorie"] if r else "Sonstiges"
    if _FROZEN.search(name) or cat == "Tiefkühlware":
        return "tk"
    if cat == "Konserven":
        return "schrank"
    for words, place in _NAMES:
        if re.search(words, name, re.I) and not re.search(r"frühlings|lauchzwiebel|spring onion|salat", name, re.I):
            return place
    return "schrank" if cat in CUPBOARD else "kuehl" if cat in FRIDGE else ""


def until(name, cat, place, today=None):
    """Rough date for something bought or frozen today, None = no idea (the cupboard keeps what is printed on the pack)."""
    today = today or date.today()
    if place not in ("kuehl", "tk"):
        return None
    i = 1 if place == "tk" else 0
    n = _CATEGORY_DAYS.get(cat, (7, 180))[i]
    if cat not in ("Konserven", "Würzmittel & Saucen", "Getränke"):
        n = next((d[i + 1] for d in _DAYS if re.search(d[0], name, re.I)), n)
    return str(today + timedelta(days=n))


def lead(place, days):
    """„Soon“ in the fridge means the next two days: half of it would always run out soon otherwise."""
    return min(days, FRIDGE_LEAD) if place == "kuehl" else days


def thawed(name, cat, today=None):
    return str((today or date.today()) + timedelta(days=1 if cat in SHORT or re.search(_DAYS[0][0] + "|" + _DAYS[1][0], name, re.I) else 2))
