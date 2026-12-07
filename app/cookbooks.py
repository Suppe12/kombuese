"""Cookbooks: named collections of recipes in a household, exported as one PDF (cover, contents, recipes, back cover).

Everyone in the household sees every cookbook; the account that made it and the household's admins change it.
A recipe can be in any number of cookbooks. Tables live in the household's database:
  kochbuch (id, name, untertitel, owner = account id, erstellt, geaendert)
  kochbuch_rezept (kochbuch_id, rezept_id = rezept.id, pos): the order of the recipes in the book.
Rows of recipes that no longer exist are skipped when read."""
import store
from store import Error

MAX_NAME = 80
MAX_SUB = 120


def init():
    with store.con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS kochbuch (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              untertitel TEXT NOT NULL DEFAULT '',
              owner INTEGER,                       -- account id (instance database)
              erstellt TEXT NOT NULL,
              geaendert TEXT
            );
            CREATE TABLE IF NOT EXISTS kochbuch_rezept (
              kochbuch_id INTEGER NOT NULL,
              rezept_id TEXT NOT NULL,
              pos INTEGER NOT NULL DEFAULT 0,
              PRIMARY KEY (kochbuch_id, rezept_id)
            );
        """)


def can_edit(book, me):
    """The owner and the household's admins; AI runs inside the app only read."""
    if not me or me.get("via") == "agent":
        return False
    return me.get("role") == "admin" or (me.get("id") is not None and me.get("id") == book["owner"])


def _names():
    import households
    return {m["id"]: m["name"] for m in households.members()}


def _recipe_ids(c, bid):
    """Recipe rows of a book in order (only recipes that still exist)."""
    return c.execute("SELECT r.id, r.slug, r.name, r.bild FROM kochbuch_rezept k JOIN rezept r ON r.id = k.rezept_id"
                     " WHERE k.kochbuch_id=? ORDER BY k.pos, r.name COLLATE NOCASE", (bid,)).fetchall()


def _out(b, rows, me, names):
    return {"id": b["id"], "name": b["name"], "untertitel": b["untertitel"], "owner": b["owner"],
            "owner_name": names.get(b["owner"], ""), "erstellt": b["erstellt"], "geaendert": b["geaendert"],
            "anzahl": len(rows), "slugs": [r["slug"] for r in rows],
            "bilder": [r["slug"] for r in rows if r["bild"]][:6], "darf": can_edit(b, me)}


def _book(c, bid):
    b = c.execute("SELECT * FROM kochbuch WHERE id=?", (int(bid),)).fetchone()
    if not b:
        raise Error("Kochbuch nicht gefunden")
    return b


def list_all(me):
    names = _names()
    with store.con() as c:
        books = c.execute("SELECT * FROM kochbuch ORDER BY name COLLATE NOCASE").fetchall()
        return [_out(b, _recipe_ids(c, b["id"]), me, names) for b in books]


def get(bid, me):
    """One cookbook with its recipes in order (the fields of the recipe list)."""
    import recipes
    with store.con() as c:
        b = _book(c, bid)
        rows = _recipe_ids(c, b["id"])
    out = _out(b, rows, me, _names())
    by_id = {r["id"]: r for r in recipes.list_all()}
    out["rezepte"] = [by_id[r["id"]] for r in rows if r["id"] in by_id]
    return out


def _clean(name, sub):
    name = " ".join(str(name or "").split())[:MAX_NAME]
    if not name:
        raise Error("Name fehlt")
    return name, " ".join(str(sub or "").split())[:MAX_SUB]


def create(name, sub, me):
    name, sub = _clean(name, sub)
    with store.lock, store.con() as c:
        bid = c.execute("INSERT INTO kochbuch(name, untertitel, owner, erstellt, geaendert) VALUES(?,?,?,?,?)",
                        (name, sub, me.get("id"), store.now(), store.now())).lastrowid
    return get(bid, me)


def _editable(c, bid, me):
    b = _book(c, bid)
    if not can_edit(b, me):
        raise PermissionError("Nur wer das Kochbuch angelegt hat oder Admins dürfen es ändern")
    return b


def update(bid, data, me):
    """{name, untertitel, reihenfolge: [slug, …]}; every field is optional."""
    with store.lock, store.con() as c:
        b = _editable(c, bid, me)
        if "name" in data or "untertitel" in data:
            name, sub = _clean(data.get("name", b["name"]), data.get("untertitel", b["untertitel"]))
            c.execute("UPDATE kochbuch SET name=?, untertitel=? WHERE id=?", (name, sub, b["id"]))
        if isinstance(data.get("reihenfolge"), list):
            ids = {r["slug"]: r["id"] for r in _recipe_ids(c, b["id"])}
            order = [ids[s] for s in data["reihenfolge"] if s in ids]
            order += [i for i in ids.values() if i not in order]  # recipes the list forgot stay, at the end
            for pos, rid in enumerate(order):
                c.execute("UPDATE kochbuch_rezept SET pos=? WHERE kochbuch_id=? AND rezept_id=?", (pos, b["id"], rid))
        c.execute("UPDATE kochbuch SET geaendert=? WHERE id=?", (store.now(), b["id"]))
    return get(bid, me)


def delete(bid, me):
    with store.lock, store.con() as c:
        b = _editable(c, bid, me)
        c.execute("DELETE FROM kochbuch_rezept WHERE kochbuch_id=?", (b["id"],))
        c.execute("DELETE FROM kochbuch WHERE id=?", (b["id"],))
    return {"ok": True}


def set_recipe(bid, slug, inside, me):
    """Put a recipe into the book (at the end) or take it out."""
    r = store.recipe(slug)
    with store.lock, store.con() as c:
        b = _editable(c, bid, me)
        if inside:
            pos = c.execute("SELECT COALESCE(MAX(pos), -1) + 1 FROM kochbuch_rezept WHERE kochbuch_id=?", (b["id"],)).fetchone()[0]
            c.execute("INSERT OR IGNORE INTO kochbuch_rezept(kochbuch_id, rezept_id, pos) VALUES(?,?,?)", (b["id"], r["id"], pos))
        else:
            c.execute("DELETE FROM kochbuch_rezept WHERE kochbuch_id=? AND rezept_id=?", (b["id"], r["id"]))
        c.execute("UPDATE kochbuch SET geaendert=? WHERE id=?", (store.now(), b["id"]))
    return get(bid, me)
