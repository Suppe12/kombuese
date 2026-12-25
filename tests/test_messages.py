"""Every message of the server exists in German and English, and reaches everyone in the right language.

* DictionaryTest reads the Python code and collects the messages people can see (error answers, raised errors, hints, notes).
  Each one has to be in the section srv of app/static/i18n.js. A new message without a pair fails here.
* LanguageTest: API tokens, MCP and AI runs get messages in the household language (the app translates on its own).
"""
import ast
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

try:
    from .harness import ServerTestCase
except ImportError:
    from harness import ServerTestCase

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
sys.path.insert(0, APP)
import i18n  # noqa: E402

# Not for people: protocol answers, examples in the API description, crypto details, the start-up of the server
SKIP_FILES = {"mcpserver.py", "openapi.py", "vapid.py", "config.py", "i18n.py"}
# Only the AI model reads these: answers of its tools and what it has to correct in a proposal
FOR_THE_MODEL = re.compile(
    r"take another recipe$|^only X ingredients found|^no photo import is waiting|^the images of this photo import are gone"
    r"|is not allowed in this run|^query missing$|^url missing$|^HTTP X|^X X: HTTP X$|^yt-dlp X$|^Plan X X: X$"
    r"|^why: |^meal: |^action like"
    r"|^X \(HTTP X from the AI server|^Server: X \(X\)$")  # start with a constant, checked in test_messages_with_constants
PH = "X"


def texts(n):
    """The strings an expression can become, placeholders as X."""
    if isinstance(n, ast.Constant):
        return [n.value] if isinstance(n.value, str) else []
    if isinstance(n, ast.JoinedStr):
        return ["".join(v.value if isinstance(v, ast.Constant) else PH for v in n.values)]
    if isinstance(n, ast.IfExp):
        return texts(n.body) + texts(n.orelse)
    if isinstance(n, ast.BoolOp):
        return [x for v in n.values for x in texts(v)]
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        return [a + b for a in texts(n.left) or [PH] for b in texts(n.right) or [PH]]
    return []


def messages():
    for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
        name = os.path.basename(path)
        if name in SKIP_FILES:
            continue
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            found = []
            if isinstance(n, ast.Dict):
                for k, v in zip(n.keys, n.values):
                    if isinstance(k, ast.Constant) and k.value in ("error", "note"):
                        found += texts(v)
            elif isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and n.exc.args:
                found += texts(n.exc.args[0])
            elif isinstance(n, ast.Call) and n.args and re.search(r"(errors|hints|fehler|hinweise)\.append$", ast.unparse(n.func)):
                found += texts(n.args[0])
            elif isinstance(n, ast.Assign) and re.match(r"(errors\[|err$|why$)", ast.unparse(n.targets[0])):
                found += texts(n.value)
            for text in found:
                if re.search(r"[A-Za-zÄÖÜäöüß]{3}", text) and not FOR_THE_MODEL.search(text):
                    yield f"{name}:{n.lineno}", text


class DictionaryTest(unittest.TestCase):
    def test_every_message_is_in_the_dictionary(self):
        found = list(messages())
        self.assertGreater(len(found), 250, "the scan no longer finds the messages")
        missing = sorted({f"{where}  {text}" for where, text in found if not i18n.find(text) and i18n.tr(text, "de") == i18n.tr(text, "en")})
        self.assertEqual(missing, [], "\nMessages without a pair 'srv.…' in app/static/i18n.js:\n" + "\n".join(missing))

    def test_pairs_are_complete(self):
        for key, p in i18n.pairs().items():
            self.assertEqual(set(p), {"de", "en"}, key)
            self.assertEqual(sorted(i18n.PLACEHOLDER.findall(p["de"])), sorted(i18n.PLACEHOLDER.findall(p["en"])), key)

    def test_both_directions(self):
        for de, en in (("nicht erlaubt", "not allowed"),
                       ("Höchstens 6 Bilder", "At most 6 images"),
                       ("Einkaufsliste: nicht eingerichtet", "Shopping list: not set up"),
                       ("ntfy: nicht erreichbar: Zeit um", "ntfy: unreachable: Zeit um"),
                       ("Link abgelehnt: Server nicht gefunden: x.example", "link refused: host not found: x.example"),
                       ("dieser Link ist kein Video, das yt-dlp kennt. yt-dlp: ERR", "this link is not a video yt-dlp knows. yt-dlp: ERR")):
            self.assertEqual(i18n.tr(de, "en"), en)
            self.assertEqual(i18n.tr(en, "de"), de)
            self.assertEqual(i18n.tr(de, "de"), de)
        self.assertEqual(i18n.tr("Omas Suppe", "en"), "Omas Suppe", "unknown texts stay")

    def test_messages_with_constants(self):
        import ai
        import integrations
        for text in (f"{ai.NO_VISION} (HTTP 400 from the AI server: no). Choose a model with vision in Settings → AI.",
                     f"Server: {integrations.LOCAL_REFUSED} (192.168.0.2)"):
            self.assertIsNotNone(i18n.find(text), text)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_app_translates_the_same(self):
        samples = sorted({t for _, t in messages()})[:400]
        code = """const fs=require('fs'),vm=require('vm');const [src,lang]=[process.argv[1],process.argv[2]];
const c={localStorage:{getItem:()=>lang,setItem(){}},document:{documentElement:{},querySelectorAll:()=>[]},window:{},location:{},console};
vm.createContext(c);vm.runInContext(fs.readFileSync(src,'utf8')+';globalThis.f=srv;globalThis.g=jobNote',c);
const s=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify([s.map(c.f),c.g('POST /api/mealprep/ablauf returned 403 "nicht erlaubt"'),c.g('No recipes yet')]))"""
        for lang in ("de", "en"):
            r = subprocess.run(["node", "-e", code, os.path.join(APP, "static", "i18n.js"), lang], input=json.dumps(samples).encode(), capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            out, technical, plain = json.loads(r.stdout)
            self.assertEqual(out, [i18n.tr(s, lang) for s in samples])
            self.assertNotIn("/api/", technical)
            self.assertEqual(plain, "No recipes yet")


class LanguageTest(ServerTestCase):
    def test_tokens_get_the_household_language(self):
        c = self.server.client(token=self.token()["token"])
        for lang, text in (("en", "not allowed"), ("de", "nicht erlaubt")):
            self.ok(self.admin.post("/api/household", {"language": lang}))
            r = c.get("/api/push/key")
            self.assertEqual((r.status, r.json()["error"]), (403, text))
            r = self.server.client().get("/api/rezepte")  # nobody signed in: language of the first household
            self.assertEqual((r.status, r.json()["error"]), (401, i18n.tr("Nicht angemeldet", lang)))
            cal = c.get("/kalender.ics").text
            self.assertIn("BEGIN:VCALENDAR", cal)

    def test_calendar_language(self):
        c = self.server.client(token=self.token()["token"])
        day = self.ok(self.admin.get("/api/woche"))["heute"]
        self.ok(self.admin.post("/api/plan", {"datum": day, "typ": "dinner", "titel": "Chili"}))
        for lang, text in (("en", "SUMMARY:Dinner: Chili"), ("de", "SUMMARY:Abendessen: Chili")):
            self.ok(self.admin.post("/api/household", {"language": lang}))
            self.assertIn(text, c.get("/kalender.ics").text)


if __name__ == "__main__":
    unittest.main()
