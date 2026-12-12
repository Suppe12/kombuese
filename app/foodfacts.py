"""Nutrients per 100 g from Open Food Facts, for swapping an ingredient while cooking (#72).

Search by name (GET /api/naehrwerte/suche?q=) or barcode (GET /api/naehrwerte/barcode/<code>). Only the product name,
brand, code and kcal, protein, carbohydrates and fat per 100 g come back. KOMBUESE_FOODFACTS_URL sets another
Open Food Facts address (e.g. a mirror); "off" switches it off. The app does the swap maths itself (index.html, swapDelta).
"""
import json
import re
import urllib.error
import urllib.parse

import config
import netsafe

UA = "Kombuese (self-hosted kitchen app; github.com/Suppe12/kombuese)"
FIELDS = "code,product_name,product_name_de,product_name_en,generic_name,brands,quantity,nutriments"
KEYS = {"kcal": "energy-kcal_100g", "protein": "proteins_100g", "kh": "carbohydrates_100g", "fett": "fat_100g"}


class Error(Exception):
    pass


def _base():
    url = config.FOODFACTS_URL
    if not url or url.lower() == "off":
        raise Error("Open Food Facts ist ausgeschaltet")
    return url


def _get(url):
    try:
        data, _, _, _ = netsafe.open_url(url, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=15, max_bytes=3 * 1024 * 1024)
        return json.loads(data.decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:  # 429/503: Open Food Facts limits searches to about 10 a minute
        raise Error(f"Open Food Facts nicht erreichbar (HTTP {e.code})") from None
    except (netsafe.Blocked, urllib.error.URLError, OSError, ValueError) as e:
        raise Error(f"Open Food Facts nicht erreichbar ({type(e).__name__})") from None


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 1) if 0 <= x <= 1000 else None


def product(p, lang="de"):
    """One Open Food Facts product → {code, name, marke, menge, pro100: {kcal, protein, kh, fett}} or None without kcal."""
    n = p.get("nutriments") or {}
    per100 = {k: _num(n.get(v)) for k, v in KEYS.items()}
    if per100["kcal"] is None and _num(n.get("energy_100g")) is not None:  # only kJ given
        per100["kcal"] = round(_num(n.get("energy_100g")) / 4.184, 1)
    name = (p.get(f"product_name_{lang}") or p.get("product_name") or p.get("generic_name") or "").strip()
    if per100["kcal"] is None or not name:
        return None
    return {"code": str(p.get("code") or ""), "name": name[:120], "marke": str(p.get("brands") or "").split(",")[0].strip()[:80],
            "menge": str(p.get("quantity") or "")[:40], "pro100": per100}


def search(q, lang="de"):
    q = re.sub(r"\s+", " ", str(q or "")).strip()[:100]
    if len(q) < 2:
        raise Error("Suchbegriff zu kurz")
    d = _get(f"{_base()}/cgi/search.pl?" + urllib.parse.urlencode({
        "search_terms": q, "search_simple": 1, "action": "process", "json": 1, "page_size": 20, "fields": FIELDS, "lc": lang}))
    out = [x for x in (product(p, lang) for p in d.get("products") or []) if x]
    return out[:12]


def barcode(code, lang="de"):
    if not re.fullmatch(r"\d{6,14}", str(code or "")):
        raise Error("Barcode: 6 bis 14 Ziffern")
    d = _get(f"{_base()}/api/v2/product/{code}.json?" + urllib.parse.urlencode({"fields": FIELDS}))
    p = product(d.get("product") or {}, lang) if d.get("status") in (1, "1", "success") or d.get("product") else None
    if not p:
        raise Error("Produkt nicht gefunden oder ohne Nährwerte")
    return p


def apply_swaps(pp, swaps):
    """Nutrients per serving of an eaten meal with ingredients swapped this time: each swap brings the change per
    serving (delta, worked out in the app from the amounts and the values per 100 g). → (new pp, [„A → B“])."""
    pp, names = dict(pp), []
    for sw in (swaps or [])[:10]:
        if not isinstance(sw, dict):
            continue
        d = sw.get("delta") or {}
        for k in ("kcal", "protein", "kh", "fett"):
            try:
                v = max(-5000.0, min(5000.0, float(d.get(k) or 0)))
            except (TypeError, ValueError):
                v = 0.0
            if pp.get(k) is not None:
                pp[k] = max(0.0, pp[k] + v)
        a, b = str(sw.get("von") or "").strip()[:60], str(sw.get("nach") or "").strip()[:60]
        if a and b:
            names.append(f"{a} → {b}")
    return pp, names
