import json
import os
import tempfile
import unittest

from tests._load import load, read_json

c = load("seed-coach", "coach.py")


class Coach(unittest.TestCase):
    def test_bank_is_valid(self):
        bank = read_json(c.BANK)
        self.assertGreaterEqual(len(bank), 40)
        ids = [q["id"] for q in bank]
        self.assertEqual(len(ids), len(set(ids)))
        for q in bank:
            self.assertIn(q["difficulty"], (1, 2, 3))
            self.assertTrue(q["q"].endswith("?"))

    def test_drill_deterministic_and_sized(self):
        a = c.drill(8, seed=3, seed_dir="/nonexistent")
        self.assertEqual(len(a), 8)
        self.assertEqual(a, c.drill(8, seed=3, seed_dir="/nonexistent"))

    def test_tailored_from_model(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "model.json"), "w") as fh:
                json.dump({"summary": {"runway_months": 11, "default_alive": False, "breakeven_month": None,
                                       "unit": {"ltv_to_cac": 1.8, "cac_payback_months": 20}}}, fh)
            qs = c.tailored(d)
            text = " ".join(q["q"] for q in qs)
            self.assertIn("1.8x", text)
            self.assertIn("11 months", text)
            self.assertTrue(c.drill(3, seed_dir=d)[0]["tailored"])

    def test_grade_rewards_good_answer(self):
        good = c.grade("We have 412 paying subscribers, up 21% month over month, because offices order twice a day. Our HSR pilot kept 61% at month three.")
        bad = c.grade("So, that's a great question. I think basically we are kind of a revolutionary platform that will hopefully disrupt food.")
        self.assertGreater(good["score"], bad["score"])
        self.assertGreaterEqual(good["score"], 8)
        self.assertTrue(any("filler" in n for n in bad["notes"]))


if __name__ == "__main__":
    unittest.main()


class Filters(unittest.TestCase):
    def test_difficulty_filter(self):
        qs = c.drill(50, seed=1, seed_dir="/nonexistent", difficulty=3)
        self.assertTrue(qs)
        self.assertTrue(all(q["difficulty"] == 3 for q in qs))
