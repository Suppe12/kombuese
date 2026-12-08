"""Standard tags are German keys (filters rely on them); English shows them translated, in the app and in the PDF."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import printing  # noqa: E402


class TagsEnTest(unittest.TestCase):
    def test_pdf_map_matches_app_map(self):
        js = open(os.path.join(ROOT, "app", "static", "i18n.js"), encoding="utf-8").read()
        block = re.search(r"_rcats: \{([^}]*)\}", js[js.index("_rcats: {\n"):]).group(1)
        app = dict(re.findall(r'"([^"]+)": "([^"]+)"', block))
        self.assertEqual(printing.TAGS_EN, app)

    def test_recipe_view_translates_tags(self):
        html = open(os.path.join(ROOT, "app", "static", "index.html"), encoding="utf-8").read()
        self.assertIn("esc(rcat(x))", html)


if __name__ == "__main__":
    unittest.main()
