"""A cookbook as one PDF: cover (photo collage and title), contents with page numbers, every recipe on new pages
(the sheet of the print view, servings as in the recipe), back cover.

Gotenberg renders one HTML page (/kochbuch/<id>/druck?pdf=1). Page numbers come from CSS page margin boxes
(@page { @bottom-right { content: counter(page) } }); cover and back cover are named pages without them, the cover
counts as page 1 like in a printed book. The contents need to know where each recipe starts before the book is
rendered: every recipe is rendered alone first (the same sheet, page size and margins) and its pages are counted.
The counts are kept per recipe version, so the next export of the same book only renders the book itself.
The contents have a fixed row height, so their own page count is known in advance."""
import concurrent.futures
import re
import threading
from datetime import date

import cookbooks
import printing
import recipes
import store
from printing import _e

_pages = {}  # (household, recipe id, changed, lang) -> number of pages
_lock = threading.Lock()
MAX_RECIPES = 150
TOC_FIRST, TOC_NEXT = 24, 29  # rows on the first contents page (below the heading) and on the following ones

T = {"de": {"inhalt": "Inhalt", "rezepte": "Rezepte", "rezept": "Rezept", "von": "Zusammengestellt von",
            "seite": "Seite", "monate": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                                         "November", "Dezember"]},
     "en": {"inhalt": "Contents", "rezepte": "recipes", "rezept": "recipe", "von": "Compiled by",
            "seite": "Page", "monate": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                                        "November", "December"]}}


class Error(Exception):
    pass


def count_pages(data):
    """Pages of a PDF from Chromium (page objects are plain dictionaries there)."""
    return max(1, len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", data)))


def _key(r, lang):
    return (store.household_id(), r["id"], r.get("geaendert") or "", lang)


def known_pages(rows, lang):
    """{recipe id: pages} of the counts already known (all of them or some)."""
    with _lock:
        return {r["id"]: _pages[_key(r, lang)] for r in rows if _key(r, lang) in _pages}


def measure(rows, lang):
    """Render every recipe of the book alone that has no count yet, four at a time."""
    todo = [r for r in rows if r["id"] not in known_pages(rows, lang)]
    hid = store.household_id()

    def one(r):
        with store.in_household(hid):
            n = count_pages(printing.pdf(r["slug"], None, lang))
            with _lock:
                _pages[_key(r, lang)] = n

    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for f in [ex.submit(one, r) for r in todo]:
            f.result()  # the first error (printing.Error) goes up


def _rows(book):
    with store.con() as c:
        rows = []
        for s in book["slugs"]:
            r = c.execute("SELECT id, slug, name, bild, geaendert FROM rezept WHERE slug=?", (s,)).fetchone()
            if r:
                rows.append(dict(r))
    return rows


def _css_str(s):
    """A CSS string literal (the book's name in the page footer)."""
    return '"' + "".join(c if c.isalnum() or c in " -_.,:;!?&'()" else f"\\{ord(c):x} " for c in s) + '"'


def _toc_pages(n):
    return 1 if n <= TOC_FIRST else 1 + -(-(n - TOC_FIRST) // TOC_NEXT)


def _collage(slugs_with_ids, cls):
    cells = "".join(f'<div style="background-image:url(\'/mimg/{rid}/original.webp\')"></div>' for rid in slugs_with_ids)
    return f'<div class="{cls} n{len(slugs_with_ids)}">{cells}</div>'


BOOK_CSS = """
@page { margin: 13mm 14mm 14mm; @bottom-left { content: NAME; font: 7.5pt sans-serif; color: #a89a8c; vertical-align: middle; }
  @bottom-right { content: counter(page); font: 700 8pt sans-serif; color: #c4502c; vertical-align: middle; } }
@page deckel { margin: 0; @bottom-left { content: none; } @bottom-right { content: none; } }
body { background: #fff; }
.deckel { page: deckel; width: 210mm; height: 297mm; position: relative; overflow: hidden; break-after: page; }
.vorne { background: #fbf6ef; }
.collage { position: absolute; left: 0; right: 0; top: 0; height: 214mm; display: grid; gap: 1.6mm; background: #fbf6ef; }
.collage div, .streifen div { background: #e9dccd center/cover no-repeat; }
.collage.n1 { grid-template: 1fr / 1fr; }
.collage.n2 { grid-template: 1fr / 1fr 1fr; }
.collage.n3 { grid-template: 1fr 1fr / 1.4fr 1fr; } .collage.n3 div:first-child { grid-row: span 2; }
.collage.n4 { grid-template: 1fr 1fr / 1fr 1fr; }
.collage.n5 { grid-template: 1fr 1fr / 1.3fr 1fr 1fr; } .collage.n5 div:first-child { grid-row: span 2; }
.collage.n6 { grid-template: 1fr 1fr / 1fr 1fr 1fr; }
.collage.n0 { background: radial-gradient(circle at 20% 25%, #ffb27d 0 18%, transparent 19%), radial-gradient(circle at 78% 60%, #f7c95c 0 14%, transparent 15%),
  radial-gradient(circle at 60% 15%, #ffd0b0 0 8%, transparent 9%), linear-gradient(135deg, #ff8a5c, #c8432a); }
.verlauf { position: absolute; left: 0; right: 0; top: 170mm; height: 44mm; background: linear-gradient(to bottom, rgba(251,246,239,0), #fbf6ef); }
.titel { position: absolute; left: 18mm; right: 18mm; top: 190mm; background: #fffdf9; border-radius: 5mm; padding: 11mm 13mm 10mm;
  box-shadow: 0 2mm 8mm rgba(42,33,27,.16); border-top: 2.2mm solid #ef6c45; }
.titel .kl { font: 700 8pt sans-serif; letter-spacing: 2.4px; text-transform: uppercase; color: #ef6c45; margin-bottom: 4mm; }
.titel h1 { font-size: 34pt; line-height: 1.05; margin: 0; letter-spacing: -.6px; color: #2a211b; }
.titel p { margin: 4mm 0 0; font-size: 12.5pt; color: #6b5d51; font-style: italic; }
.marke { position: absolute; left: 18mm; right: 18mm; bottom: 14mm; display: flex; align-items: center; gap: 3mm; font: 700 10pt sans-serif;
  color: #6b5d51; }
.marke img { width: 9mm; height: 9mm; border-radius: 2.2mm; }
.marke span { margin-left: auto; font-weight: 400; color: #a89a8c; }
.inhalt { break-after: page; }
.inhalt .kl { font: 700 8pt sans-serif; letter-spacing: 2.4px; text-transform: uppercase; color: #ef6c45; margin: 6mm 0 2mm; }
.inhalt h2 { font-size: 28pt; color: #2a211b; margin: 0 0 8mm; letter-spacing: -.4px; }
.zeile { display: flex; align-items: center; gap: 3.5mm; height: 8.6mm; border-bottom: 1px solid #f0e7dc; color: #2a211b; text-decoration: none; }
.zeile .nr { width: 7mm; font: 700 8pt sans-serif; color: #a89a8c; text-align: right; flex: none; }
.zeile .bild { width: 6.4mm; height: 6.4mm; border-radius: 50%; background: #f0e7dc center/cover; flex: none; }
.zeile .name { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 11pt; }
.zeile .s { font: 700 9.5pt sans-serif; color: #c4502c; flex: none; min-width: 9mm; text-align: right; }
.blatt { break-before: page; }
.hinten { background: linear-gradient(160deg, #ff8a5c 0%, #ef6c45 45%, #c8432a 100%); color: #fff8f0; text-align: center; }
.hinten .mitte { position: absolute; left: 20mm; right: 20mm; top: 72mm; }
.streifen { display: flex; justify-content: center; gap: 5mm; margin-bottom: 14mm; }
.streifen div { width: 34mm; height: 34mm; border-radius: 50%; border: 1.4mm solid #fff8f0; box-shadow: 0 1.5mm 5mm rgba(0,0,0,.18); }
.hinten .zahl { font-size: 54pt; line-height: 1; margin: 0; }
.hinten .wort { font: 700 10pt sans-serif; letter-spacing: 3px; text-transform: uppercase; margin-top: 3mm; opacity: .9; }
.hinten .buch { font-size: 17pt; margin: 14mm 0 0; font-style: italic; }
.hinten .wer { font-size: 10.5pt; margin-top: 3mm; opacity: .9; }
.hinten .marke { justify-content: center; color: #fff8f0; bottom: 18mm; }
.hinten .welle { position: absolute; left: 0; right: 0; bottom: 0; width: 210mm; height: 48mm; display: block; }
"""


# sea at the bottom of the back cover, like in the app icon
WAVE = ('<svg class="welle" viewBox="0 0 210 48" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M0 12 Q13 6 26 12 T52 12 T78 12 T104 12 T130 12 T156 12 T182 12 T208 12 T234 12 V48 H0 Z" fill="#1f4e79"/>'
        '<path d="M0 18 Q13 12 26 18 T52 18 T78 18 T104 18 T130 18 T156 18 T182 18 T208 18 T234 18" fill="none" stroke="#fff" '
        'stroke-opacity=".35" stroke-width=".8"/></svg>')


def html(bid, lang="de", me=None):
    """The book as one HTML page. Page numbers in the contents only if the recipes were measured (pdf() does that)."""
    lang = "en" if lang == "en" else "de"
    t = T[lang]
    book = cookbooks.get(bid, me)
    rows = _rows(book)[:MAX_RECIPES]
    known = known_pages(rows, lang)
    first = 2 + _toc_pages(len(rows))  # page 1 is the cover
    starts, page = [], first
    for r in rows:
        starts.append(page if r["id"] in known else None)
        page += known.get(r["id"], 1)
    numbered = all(s is not None for s in starts)

    photos = [r["id"] for r in rows if r["bild"]]
    cover_photos = photos[:6]
    count = f"{len(rows)} {t['rezept'] if len(rows) == 1 else t['rezepte']}"
    cover = (f'<section class="deckel vorne">{_collage(cover_photos, "collage")}<div class="verlauf"></div>'
             f'<div class="titel"><div class="kl">{_e(count)}</div><h1 class="serif">{_e(book["name"])}</h1>'
             + (f'<p class="serif">{_e(book["untertitel"])}</p>' if book["untertitel"] else "")
             + '</div><div class="marke"><img src="/icon.svg" alt="">Kombüse</div></section>')

    lines = []
    for i, r in enumerate(rows):
        img = f'<span class="bild" style="background-image:url(\'/mimg/{r["id"]}/min-original.webp\')"></span>' if r["bild"] else '<span class="bild"></span>'
        num = str(starts[i]) if numbered else ""
        lines.append(f'<a class="zeile" href="#r{i}"><span class="nr">{i + 1}</span>{img}<span class="name serif">{_e(r["name"])}</span>'
                     f'<span class="s">{num}</span></a>')
    toc, rest = [lines[:TOC_FIRST]], lines[TOC_FIRST:]
    while rest:
        toc.append(rest[:TOC_NEXT])
        rest = rest[TOC_NEXT:]
    contents = "".join(f'<section class="inhalt">' + (f'<div class="kl">{_e(book["name"])}</div><h2 class="serif">{t["inhalt"]}</h2>' if n == 0 else "")
                       + "".join(chunk) + "</section>" for n, chunk in enumerate(toc))

    sheets = "".join(printing.recipe_sheet(recipes.detail(r["slug"]), None, lang).replace('<div class="blatt">', f'<div class="blatt" id="r{i}">', 1)
                     for i, r in enumerate(rows))

    today = date.today()
    who = book["owner_name"]
    strip = "".join(f'<div style="background-image:url(\'/mimg/{p}/min-original.webp\')"></div>' for p in photos[-3:][::-1])
    back = (f'<section class="deckel hinten"><div class="mitte">'
            + (f'<div class="streifen">{strip}</div>' if photos else "")
            + f'<p class="zahl serif">{len(rows)}</p><div class="wort">{t["rezepte"] if len(rows) != 1 else t["rezept"]}</div>'
            f'<p class="buch serif">{_e(book["name"])}</p>'
            f'<div class="wer">{_e(t["von"] + " " + who + " · " if who else "")}{t["monate"][today.month - 1]} {today.year}</div></div>'
            f'{WAVE}<div class="marke"><img src="/icon.svg" alt="">Kombüse</div></section>')

    css = BOOK_CSS.replace("NAME", _css_str(book["name"]))
    body = IMG.sub(lambda m: f'data-img="{m.group(1)}"', cover + contents + sheets + back)  # see IMG_JS
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><title>{_e(book["name"])}</title>
<style>{printing.CSS}</style><style>{printing.PDF_CSS}</style><style>{css}</style></head><body>
{body}
{printing.PDF_JS}{IMG_JS}
</body></html>"""


# Chromium puts WebP photos into the PDF as uncompressed bitmaps (about 800 KB each, again for every place a photo is
# used). So every photo is loaded once, turned into a JPEG of at most 1400 px and used everywhere from there: Chromium
# keeps JPEG data as it is and embeds the same picture once. Gotenberg waits for window.buchFertig.
IMG = re.compile(r'''style="background-image:url\('/mimg/([0-9a-f-]{36})/(?:min-)?original\.webp'\)"''')
IMG_JS = """<script>
window.buchFertig = false;
(async function () {
  const done = {};
  const jpeg = id => done[id] || (done[id] = new Promise(ok => {
    const i = new Image();
    i.onload = () => {
      const f = Math.min(1, 1400 / Math.max(i.naturalWidth, i.naturalHeight)), c = document.createElement('canvas');
      c.width = Math.round(i.naturalWidth * f); c.height = Math.round(i.naturalHeight * f);
      c.getContext('2d').drawImage(i, 0, 0, c.width, c.height);
      ok(c.toDataURL('image/jpeg', 0.86));
    };
    i.onerror = () => ok('');
    i.src = '/mimg/' + id + '/original.webp';
  }));
  await Promise.all([...document.querySelectorAll('[data-img]')].map(async e => {
    const u = await jpeg(e.dataset.img);
    if (u) e.style.backgroundImage = 'url("' + u + '")';
  }));
  window.buchFertig = true;
})();
</script>"""


def pdf(bid, lang="de", me=None):
    lang = "en" if lang == "en" else "de"
    book = cookbooks.get(bid, me)
    rows = _rows(book)
    if not rows:
        raise Error("Das Kochbuch hat noch keine Rezepte")
    if len(rows) > MAX_RECIPES:
        raise Error(f"Höchstens {MAX_RECIPES} Rezepte pro PDF")
    try:
        measure(rows, lang)
        return printing.render(f"/kochbuch/{int(bid)}/druck?pdf=1&lang={lang}", timeout=180, wait_for="window.buchFertig === true")
    except printing.Error as e:
        raise Error(str(e)) from None
