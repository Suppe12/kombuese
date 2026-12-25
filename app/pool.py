"""Recipe pool (#71): the households of one installation find web recipes that other households liked, before the AI
searches the web. The operator switches it on for the whole installation (instance setting, off by default).

What is shared: only swipe cards, so only recipes found on the web (own recipes, photos of dishes and books never are),
with what the card shows (title, description, web image, tags, main ingredients, time, kcal) and how many other
households liked or rejected it. Each household's admins can leave the pool (⚙️ → Household): it then gets no pool
cards and its cards count for no one else. Never shared: names of households or people, the card reason, why-no answers, stars,
notes. The pool is read live from the other households' card tables: undo, match votes and deleted recipes need no
bookkeeping. A card taken from the pool is a normal card in the receiving household (source 'pool'), so its URL is
known there from then on and a no counts for that household's dislikes like any other card. Its column pool_likes
(> 0) marks it and shows „liked by n other households“.
"""
import json
import os
import shutil

import household
import households
import store

KEY = "recipe_pool"  # meta key in household 1 (the instance database)
LIMIT = 25
COLS = "url, title, description, tags, minutes, servings, kcal, kcal_est, ingredients, meal, zutaten, image, status, mealie_slug, bloecke"


def enabled():
    with store.in_household(1), store.con() as c:
        r = c.execute("SELECT value FROM meta WHERE key=?", (KEY,)).fetchone()
    return bool(r and json.loads(r["value"]))


def set_enabled(on):
    with store.in_household(1), store.con() as c:
        c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", (KEY, json.dumps(bool(on))))


def joined():
    """This household takes part (its admins can switch that off in ⚙️ → Household)."""
    return household.get()["pool"]


def active():
    return enabled() and joined()


def _jl(v):
    try:
        out = json.loads(v or "[]")
        return out if isinstance(out, list) else []
    except ValueError:
        return []


def _others():
    """The other households taking part, with the same language as this one (a pool card is shown as it is, untranslated)."""
    me, lang = store.household_id(), household.language()
    for hid in households.ids():
        if hid == me:
            continue
        with store.in_household(hid):
            h = household.get()
            if h["language"] == lang and h["pool"]:
                yield hid


def _collect():
    """url → {votes and the card as the first household that liked it has it}, over all other households."""
    out = {}
    for hid in _others():
        with store.in_household(hid), store.con() as c:
            rows = c.execute(f"SELECT {COLS} FROM cards WHERE status IN ('like','mealie','nope')").fetchall()
        for r in rows:
            e = out.setdefault(r["url"], {"likes": 0, "nopes": 0, "card": None, "from": None})
            if r["status"] == "nope":
                e["nopes"] += 1
            else:
                e["likes"] += 1
                if e["card"] is None:
                    e["card"], e["from"] = dict(r), hid
    return out


def _known(con):
    urls = {r["url"] for r in con.execute("SELECT url FROM cards")}
    for r in con.execute("SELECT daten FROM rezept"):
        try:
            q = json.loads(r["daten"]).get("quelle")
        except ValueError:
            q = None
        if isinstance(q, str) and q.startswith("http"):
            urls.add(q.strip())
    return urls


def _blocked(card, dislikes):
    text = " ".join(_jl(card["zutaten"]) + _jl(card["ingredients"]) + [card["title"] or ""]).lower()
    return any(d and d in text for d in dislikes)


def candidates(meal, dislikes, limit=LIMIT):
    """Pool cards for this household: liked by at least as many other households as rejected them, not known here,
    without a disliked ingredient. Best liked first. dislikes: ingredient names in lower case."""
    if not active():
        return []
    with store.con() as c:
        known = _known(c)
    out = []
    for url, e in _collect().items():
        card = e["card"]
        if not card or e["likes"] < e["nopes"] or url in known or (meal and card["meal"] != meal) or _blocked(card, dislikes):
            continue
        out.append({"url": url, "title": card["title"], "meal": card["meal"], "tags": _jl(card["tags"]),
                    "main_ingredients": _jl(card["zutaten"]), "minutes": card["minutes"], "kcal": card["kcal"],
                    "bloecke": bool(card["bloecke"]), "liked_by": e["likes"], "rejected_by": e["nopes"]})
    out.sort(key=lambda x: (-(x["liked_by"] - x["rejected_by"]), -x["liked_by"], x["title"].lower()))
    return out[:limit]


def take(url, reason, dislikes):
    """Card data for a pool card of this household, or None when the URL is not (or no longer) in its pool."""
    url = str(url or "").strip()
    for c in candidates("", dislikes, limit=10_000):
        if c["url"] == url:
            break
    else:
        return None
    e = _collect()[url]
    card = e["card"]
    return {"url": url, "title": card["title"], "description": card["description"] or "", "reason": str(reason or "").strip()[:300],
            "tags": _jl(card["tags"]), "minutes": card["minutes"], "servings": card["servings"] or "", "kcal": card["kcal"],
            "kcal_est": bool(card["kcal_est"]), "ingredients": _jl(card["ingredients"]), "meal": card["meal"],
            "zutaten": _jl(card["zutaten"]), "pool_likes": e["likes"], "bloecke": bool(card["bloecke"]),
            "image_from": (e["from"], card["image"]) if card["image"] else None}


def copy_image(src, card_id, img_dir):
    """Copy the web image of the source card (it was downloaded from the recipe page) → file name or ''."""
    hid, name = src
    path = os.path.join(store.data_dir(hid), "img", os.path.basename(name))
    if not os.path.isfile(path):
        return ""
    new = f"{card_id}{os.path.splitext(path)[1]}"
    shutil.copyfile(path, os.path.join(img_dir, new))
    return new


def adopt_likes():
    """Liked pool cards of this household become recipes without an AI run: copy the recipe another household made
    from the same card (without its notes, stars and image), with the card image. → number of recipes made.
    Cards whose source recipe is gone stay liked, the AI import then makes them from the URL as usual."""
    with store.con() as c:
        rows = c.execute("SELECT id, url, title, description, image FROM cards WHERE status='like' AND pool_likes>0").fetchall()
    if not rows or not active():  # left the pool: liked pool cards are imported from their page as usual
        return 0
    lang, made = household.language(), 0
    for r in rows:
        data = None
        for hid in _others():
            with store.in_household(hid), store.con() as c:
                s = c.execute("SELECT mealie_slug FROM cards WHERE url=? AND status='mealie' AND mealie_slug!=''", (r["url"],)).fetchone()
            if not s:
                continue
            try:
                with store.in_household(hid):
                    src = store.recipe(s["mealie_slug"])
            except store.Error:  # deleted there in the meantime
                continue
            if src and (src.get("sprache") or lang) == lang:
                data = src
                break
        if not data:
            continue
        keep = {k: v for k, v in data.items() if k not in ("id", "slug", "bewertung", "bild", "notizen", "erstellt", "geaendert")}
        if (keep.get("bloecke") or {}).get("hand"):  # checked by the other household: its own words and its own decision
            keep.pop("bloecke")
        keep["quelle"] = r["url"]
        keep["beschreibung"] = r["description"] or ""  # the other household's text may hold its own card reason
        existing = store.find_recipe(keep.get("name") or r["title"])
        if existing and (existing.get("quelle") or "") == r["url"]:
            slug = existing["slug"]
        else:
            slug = store.save(keep, name=keep.get("name") or r["title"])["slug"]
            if r["image"]:
                p = os.path.join(store.data_dir(), "img", os.path.basename(r["image"]))
                if os.path.isfile(p):
                    try:
                        with open(p, "rb") as f:
                            store.save_image(slug, f.read())
                    except store.Error:
                        pass
        with store.con() as c:
            c.execute("UPDATE cards SET status='mealie', mealie_slug=?, imported=?, note='' WHERE id=? AND status='like'",
                      (slug, store.now(), r["id"]))
        made += 1
    return made
