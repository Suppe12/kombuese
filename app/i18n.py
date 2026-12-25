"""Messages of the server in the right language.

The server writes most messages in German, some modules (AI, videos, network checks) in English. The only dictionary is the
section srv of static/i18n.js, with every message in both languages. The app translates into the language of the
device with srv() in i18n.js. Everyone else who reads a message never runs that code: the AI runs inside the app, MCP
clients, scripts with an API token, push and Telegram. For them the server translates here, into the household language, with the
same rules. tests/test_messages.py checks that no message is missing in the dictionary.
"""
import functools
import json
import os
import re

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "i18n.js")
ENTRY = re.compile(r"^  'srv\.(\w+)': (\"(?:[^\"\\]|\\.)*\"),", re.M)
PLACEHOLDER = re.compile(r"\{(\w+)\}")
LISTS = ("fehler", "hinweise")  # answers that carry several messages


@functools.lru_cache(maxsize=1)
def pairs():
    """{key: {"de": text, "en": text}} from i18n.js."""
    with open(SOURCE, encoding="utf-8") as f:
        js = f.read()
    de, en = js.index("TEXTS.de = {"), js.index("TEXTS.en = {")
    out = {}
    for lang, part in (("de", js[de:en]), ("en", js[en:])):
        for key, text in ENTRY.findall(part):
            out.setdefault(key, {})[lang] = json.loads(text)
    return out


@functools.lru_cache(maxsize=1)
def _index():
    exact, patterns = {}, []
    for key, texts in pairs().items():
        for text in texts.values():
            names = PLACEHOLDER.findall(text)
            if not names:
                exact.setdefault(text, key)
                continue
            parts = PLACEHOLDER.split(text)[::2]
            patterns.append((re.compile("(.+?)".join(re.escape(p) for p in parts), re.S), key, names))
    return exact, patterns


def find(text):
    """(key, values of the placeholders) of a message, or None."""
    exact, patterns = _index()
    text = str(text or "").strip()
    if text in exact:
        return exact[text], {}
    for rx, key, names in patterns:
        m = rx.fullmatch(text)
        if m:
            return key, dict(zip(names, m.groups()))
    return None


def tr(text, lang):
    """The message in lang ("de" or "en"); a text that is not in the dictionary stays as it is."""
    if not isinstance(text, str) or not text.strip():
        return text
    if "; " in text:  # several messages in one line
        return "; ".join(tr(x, lang) for x in text.split("; "))
    hit = find(text)
    if hit:
        target = pairs()[hit[0]].get(lang)
        return PLACEHOLDER.sub(lambda m: tr(hit[1][m[1]], lang), target) if target else text
    m = re.fullmatch(r"([\w .()/-]{1,40}): (.+)", text, re.S)  # "ntfy: nicht erreichbar: …"
    return f"{m[1]}: {tr(m[2], lang)}" if m else text


def has_messages(body):
    return any(k in body for k in ("error", "errors", *LISTS))


def answer(body, lang):
    """A JSON answer (dict) with its messages in lang: error, and the lists and dicts of messages. Everything else stays."""
    out = dict(body)
    if isinstance(out.get("error"), str):
        out["error"] = tr(out["error"], lang)
    if isinstance(out.get("errors"), dict):
        out["errors"] = {k: tr(v, lang) for k, v in out["errors"].items()}
    for k in LISTS:
        if isinstance(out.get(k), list):
            out[k] = [tr(x, lang) for x in out[k]]
    return out
