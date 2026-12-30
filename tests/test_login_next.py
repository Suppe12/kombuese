"""?next= of the login page (nextPage() in app/static/login.html) only leads back into this installation, never to another
site. Found by CodeQL on 2026-12-30: "/<tab>/evil.example" passed the check, and browsers drop the tab.
Needs node, skipped without it."""
import json
import os
import re
import shutil
import subprocess
import unittest

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "static", "login.html")
OWN = "https://kitchen.example"
OTHER = ["//evil.example", "/%09/evil.example", "/%0a/evil.example", "/%0d/evil.example", "/%09%0a/evil.example", "%09//evil.example",
         "/%5Cevil.example", "/%09%5Cevil.example", "https://evil.example", "javascript:alert(1)", "/.//evil.example", "/..//evil.example"]
START = ["", "/login", "/login?next=/x", "/setup", "/auth/logout"]
PAGES = {"/rezept/chili/druck%3Fportionen%3D4": "/rezept/chili/druck?portionen=4", "/%3Fview%3Dweek": "/?view=week", "/": "/"}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class NextTest(unittest.TestCase):
    def targets(self, values):
        with open(PAGE, encoding="utf-8") as f:
            code = re.search(r"function nextPage\(\) \{.*?\n\}", f.read(), re.S).group()
        js = (f"{code}\nconst out = {json.dumps(values)}.map(v => {{ globalThis.location = {{ origin: '{OWN}', search: '?next=' + v }};"
              f" return new URL(nextPage(), '{OWN}/login').href; }}); console.log(JSON.stringify(out));")
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return dict(zip(values, json.loads(r.stdout)))

    def test_never_to_another_site(self):
        for v, url in self.targets(OTHER).items():
            self.assertTrue(url.startswith(OWN + "/"), f"{v} → {url}")

    def test_sign_in_pages_lead_to_the_start_page(self):
        for v, url in self.targets(START).items():
            self.assertEqual(url, OWN + "/", v)

    def test_own_pages_still_work(self):
        for v, url in self.targets(list(PAGES)).items():
            self.assertEqual(url, OWN + PAGES[v], v)


if __name__ == "__main__":
    unittest.main()
