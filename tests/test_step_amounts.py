"""Amounts in the text of the steps follow the servings (cooking mode, recipe view).

Only a number with the unit and the name of an ingredient changes. Times, temperatures, sizes and amounts "per serving" stay.
Needs node (the code is in app/static/index.html), skipped without it."""
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
Z = lambda name, menge=1, einheit="": {"name": name, "menge": menge, "einheit": einheit}  # noqa: E731
ING = [Z("Rinderhackfleisch", 500, "g"), Z("Zwiebeln", 2), Z("Knoblauchzehen", 2), Z("Olivenöl", 2, "EL"), Z("Tomatenmark", 2, "EL"), Z("Gemüsebrühe", 0.5, "l"),
       Z("Reis", 300, "g"), Z("Mehl", 1, "kg"), Z("Kidneybohnen", 2, "Dose"), Z("Eier", 3, "Stück"), Z("Paprika, rot", 1), Z("Salz", 0)]
CASES = [  # step, factor, with the changed numbers in [ ]
    ("500 g Hackfleisch in 2 EL Olivenöl 8 Minuten anbraten.", 2, "[1000] g Hackfleisch in [4] EL Olivenöl 8 Minuten anbraten."),
    ("2 Zwiebeln und 2 Knoblauchzehen würfeln.", 1.5, "[3] Zwiebeln und [3] Knoblauchzehen würfeln."),
    ("1 große rote Paprika in 2 cm große Stücke schneiden.", 2, "[2] große rote Paprika in 2 cm große Stücke schneiden."),
    ("Ofen auf 180 °C vorheizen, 25 Minuten backen, nach 10 Min. wenden.", 2, "Ofen auf 180 °C vorheizen, 25 Minuten backen, nach 10 Min. wenden."),
    ("1–2 EL Tomatenmark einrühren.", 2, "[2–4] EL Tomatenmark einrühren."),
    ("½ l Brühe angießen, 20–25 Minuten köcheln.", 3, "[1,5] l Brühe angießen, 20–25 Minuten köcheln."),
    ("250 ml Gemüsebrühe dazu.", 2, "[500] ml Gemüsebrühe dazu."),
    ("Je 60 g Reis pro Teller anrichten.", 2, "Je 60 g Reis pro Teller anrichten."),
    ("80 g Reis pro Portion kochen.", 2, "80 g Reis pro Portion kochen."),
    ("500 g Mehl mit 3 Eiern verkneten.", 2, "[1000] g Mehl mit [6] Eiern verkneten."),
    ("2 Dosen Kidneybohnen abgießen.", 0.5, "[1] Dosen Kidneybohnen abgießen."),
    ("Tomaten und 200 ml Wasser dazu, 1 l Wasser aufkochen.", 0.5, "Tomaten und [100] ml Wasser dazu, [0,5] l Wasser aufkochen."),
    ("100 g Butter schmelzen.", 2, "100 g Butter schmelzen."),
    ("Schritt 2: Reis 12 Minuten garen, 5 Minuten ruhen lassen.", 2, "Schritt 2: Reis 12 Minuten garen, 5 Minuten ruhen lassen."),
    ("Bei 800 W 3 Minuten erwärmen, 2 Mal umrühren.", 2, "Bei 800 W 3 Minuten erwärmen, 2 Mal umrühren."),
    ("500 g Hackfleisch anbraten.", 1, "500 g Hackfleisch anbraten."),
    ("4 Portionen in 4 Boxen füllen, Zwiebeln darüber.", 2, "4 Portionen in 4 Boxen füllen, Zwiebeln darüber."),
    # **bold**, as in the PDF
    ("**Wichtig:** Genau **300 g** Reis **12–15 Minuten** garen.", 2, "<strong>Wichtig:</strong> Genau <strong>[600] g</strong> Reis <strong>12–15 Minuten</strong> garen."),
    ("Die **300 g Reis** kochen.", 1, "Die <strong>300 g Reis</strong> kochen."),
    ("Je **60 g** Reis anrichten.", 2, "Je <strong>60 g</strong> Reis anrichten."),
    ("**<img src=x onerror=alert(1)>** dazu.", 1, "<strong>&lt;img src=x onerror=alert(1)&gt;</strong> dazu."),
    ("2 ** 3 und ein ** offen, 5 * 4.", 1, "2 ** 3 und ein ** offen, 5 * 4."),
]


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class StepAmountsTest(unittest.TestCase):
    def test_steps(self):
        data = json.dumps([{"text": t, "f": f, "zutaten": ING} for t, f, _ in CASES])
        r = subprocess.run(["node", os.path.join(HERE, "step_amounts.js")], input=data, capture_output=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        for (text, _, want), got in zip(CASES, json.loads(r.stdout)["steps"], strict=True):
            with self.subTest(text):
                self.assertEqual(got, want)
        # A recipe opens for two or as planned, one made only whole (bread) with whole batches
        self.assertEqual(json.loads(r.stdout)["start"], [20, 20, 40, 12, 2, 3, 1])
        self.assertEqual(json.loads(r.stdout)["max"], [[20, 1], [110, 1], [200, 20]])  # most servings, step of − and +


if __name__ == "__main__":
    unittest.main()
