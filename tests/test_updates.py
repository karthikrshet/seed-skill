import copy
import unittest

from tests._load import load, read_json
import os

u = load("seed-updates", "update.py")
EX = read_json(os.path.join(os.path.dirname(u.__file__), "metrics.example.json"))


class Updates(unittest.TestCase):
    def test_prev_month(self):
        self.assertEqual(u.prev_month("2027-01"), "2026-12")
        self.assertEqual(u.prev_month("2026-11"), "2026-10")

    def test_burn_and_runway(self):
        burn, avg, runway = u.burn_and_runway(EX, "2026-11")
        self.assertEqual(burn, 941000 - 902300)
        self.assertAlmostEqual(avg, ((1012000 - 978500) + (978500 - 941000) + (941000 - 902300)) / 3)
        self.assertAlmostEqual(runway, 902300 / avg)

    def test_raise_is_not_negative_burn(self):
        m = copy.deepcopy(EX)
        m["cash_month_end"]["2026-11"] = 1_900_000
        m["raises"] = {"2026-11": 1_000_000}
        burn, _, _ = u.burn_and_runway(m, "2026-11")
        self.assertEqual(burn, 941000 - 1_900_000 + 1_000_000)

    def test_write(self):
        text, warns = u.write(EX)
        self.assertTrue(text.startswith("Subject: Tiffinly update, 2026-11"))
        self.assertIn("+2.5 pp", text)       # rates change in percentage points
        self.assertIn("## Lowlights", text)
        self.assertEqual(warns, [])

    def test_tough_month_subject_and_warnings(self):
        m = copy.deepcopy(EX)
        m["kpis"][0]["values"]["2026-11"] = 300
        m["lowlights"] = []
        m["asks"] = []
        text, warns = u.write(m)
        self.assertIn("tough month", text.splitlines()[0])
        self.assertEqual(len(warns), 2)

    def test_check_gaps(self):
        m = copy.deepcopy(EX)
        del m["kpis"][0]["values"]["2026-09"]
        self.assertTrue(any("gap" in i for i in u.check(m)))


if __name__ == "__main__":
    unittest.main()


class Plain(unittest.TestCase):
    def test_plain_has_no_markdown(self):
        text, _ = u.write(EX)
        plain = u.to_plain(text)
        self.assertNotIn("|", plain)
        self.assertNotIn("## ", plain)
        self.assertIn("NUMBERS", plain)
        self.assertIn("MRR:", plain)
