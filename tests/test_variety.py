"""Variety of a refill: add_card answers SIMILAR for a second card of the same kind of dish (issue: 4× scrambled eggs in one run)."""
import os
import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import jobs  # noqa: E402


class DishKindTest(unittest.TestCase):
    def test_kind(self):
        for title, kind in [("Rührei mit Spinat", "rührei"), ("Breakfast-Burrito mit Ei", "burrito"), ("Eier-Muffins", "muffin"),
                            ("Ofengemüse & Feta aus dem Blech", "ofengemüse"), ("Pumpkin coconut curry", "curry"),
                            ("Chickpea curry with spinach", "curry"), ("", "")]:
            self.assertEqual(jobs.dish_kind(title), kind, title)

    def test_same_kind(self):
        same = [("Rührei mit Spinat", "Cremiges Rührei mit Tomaten"), ("Frühstücksburrito", "Breakfast-Burrito mit Ei"),
                ("Eier-Muffins", "Gemüse-Eiermuffins"), ("Wirsingeintopf", "Linseneintopf mit Würstchen"),
                ("Hähnchen-Curry", "Pumpkin coconut curry"), ("Ofengemüse mit Feta", "Ofengemüse & Feta aus dem Blech")]
        other = [("Overnight Oats", "Chia-Pudding mit Beeren"), ("Spaghetti mit Knoblauch", "Lachs mit Spargel"),
                 ("Kürbissuppe", "Kürbis-Risotto"), ("Shakshuka", "Pancakes")]
        for a, b in same:
            self.assertTrue(jobs.same_kind(jobs.dish_kind(a), jobs.dish_kind(b)), (a, b))
        for a, b in other:
            self.assertFalse(jobs.same_kind(jobs.dish_kind(a), jobs.dish_kind(b)), (a, b))

    def test_similar_card_only_open_recent_same_meal(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE cards (id INTEGER PRIMARY KEY, title TEXT, meal TEXT, status TEXT, added TEXT)")
        now = datetime.now(timezone.utc)
        rows = [(1, "Rührei mit Spinat", "fruehstueck", "neu", now),
                (2, "Linseneintopf", "haupt", "neu", now - timedelta(hours=5)),   # older than this run
                (3, "Hähnchen-Curry", "haupt", "like", now),                      # already swiped
                (4, "Kürbissuppe", "haupt", "neu", now)]
        for i, t, m, s, a in rows:
            c.execute("INSERT INTO cards VALUES(?,?,?,?,?)", (i, t, m, s, a.isoformat(timespec="seconds")))
        self.assertEqual(jobs.similar_card(c, "Cremiges Rührei", "fruehstueck")[0], 1)
        self.assertIsNone(jobs.similar_card(c, "Cremiges Rührei", "haupt"))
        self.assertIsNone(jobs.similar_card(c, "Wirsingeintopf", "haupt"))
        self.assertIsNone(jobs.similar_card(c, "Kichererbsen-Curry", "haupt"))
        self.assertEqual(jobs.similar_card(c, "Tomatensuppe", "haupt")[0], 4)


if __name__ == "__main__":
    unittest.main()
