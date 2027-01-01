"""English plurals of units in amounts that come as text ("2 Dose" → "2 cans") and in unit(u, n). Needs node, skipped without it."""
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TEXTS = {"1 Dose": "1 can", "2 Dose": "2 cans", "2 Dosen": "2 cans", "½ Dose": "½ can", "0,5 Dose": "0,5 can", "1½ Dose": "1½ cans", "1,5 Dose": "1,5 cans",
         "1–2 Dose": "1–2 cans", "0,5–1 Dose": "0,5–1 can", "3 Stück": "3 pcs", "1 Stück": "1 pc", "Stück": "pc", "2 Bund": "2 bunches", "2 EL": "2 tbsp",
         "500 g": "500 g", "200 g + 2 Dose": "200 g + 2 cans", "2 Becher, 1 Glas": "2 tubs, 1 jar", "12 Scheibe": "12 slices", "4 Blatt": "4 leaves"}
PAIRS = [("Dose", 2, "cans", "Dosen"), ("Dose", 1, "can", "Dose"), ("Dose", None, "can", "Dose"), ("Dosen", 3, "cans", "Dosen"), ("Tasse", 2, "cups", "Tasse"),
         ("g", 200, "g", "g"), ("Glas", 1.5, "jars", "Gläser"), ("", 3, "", "")]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class UnitsTest(unittest.TestCase):
    def test_plurals(self):
        r = subprocess.run(["node", os.path.join(HERE, "units_en.js")], input=json.dumps({"texts": list(TEXTS), "pairs": [p[:2] for p in PAIRS]}).encode(),
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        out = json.loads(r.stdout)
        self.assertEqual((out["en"]["lang"], out["de"]["lang"]), ("en", "de"))
        self.assertEqual(dict(zip(TEXTS, out["en"]["texts"])), TEXTS)
        self.assertEqual(out["de"]["texts"], list(TEXTS), "German texts stay as the server wrote them")
        self.assertEqual(out["en"]["pairs"], [p[2] for p in PAIRS])
        self.assertEqual(out["de"]["pairs"], [p[3] for p in PAIRS])


if __name__ == "__main__":
    unittest.main()
