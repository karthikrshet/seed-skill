import copy
import unittest

from tests._load import load, read_json

mk = load("seed-market", "market.py")
EX = read_json(mk.EXAMPLE)


class Market(unittest.TestCase):
    def test_example(self):
        r = mk.size(EX)
        self.assertAlmostEqual(r["top_down"]["sam"][1], 8e9 * 0.70 * 0.15)
        self.assertAlmostEqual(r["bottom_up"]["sam"][1], 1.2e6 * 700 + 5e5 * 450)
        self.assertEqual(r["sam"], r["bottom_up"]["sam"])
        self.assertAlmostEqual(r["som"][1], r["sam"][1] * 0.03)

    def test_ranges_ordered(self):
        r = mk.size(EX)
        for key in ("tam", "sam", "som"):
            lo, v, hi = r[key]
            self.assertLessEqual(lo, v)
            self.assertLessEqual(v, hi)

    def test_placeholder_sources_flagged(self):
        flags = mk.size(EX)["flags"]
        self.assertTrue(any("Placeholder source" in f for f in flags))

    def test_triangulation_flag(self):
        m = copy.deepcopy(EX)
        m["bottom_up"]["segments"][0]["units"] = 12_000_000
        m["bottom_up"]["segments"][0]["high_units"] = 15_000_000
        self.assertTrue(any("differ by" in f for f in mk.size(m)["flags"]))

    def test_aggressive_som(self):
        m = copy.deepcopy(EX)
        m["som"]["share_pct"] = 25
        self.assertTrue(any("aggressive" in f for f in mk.size(m)["flags"]))

    def test_bad_pct(self):
        m = copy.deepcopy(EX)
        m["top_down"]["filters"][0]["pct"] = 150
        with self.assertRaises(mk.InputError):
            mk.size(m)

    def test_low_above_value_refused(self):
        m = copy.deepcopy(EX)
        m["top_down"]["base"]["low"] = 9e9
        with self.assertRaises(mk.InputError):
            mk.size(m)

    def test_inr_format(self):
        self.assertEqual(mk.fmt(25_000_000, "INR"), "₹2.5 Cr")
        self.assertEqual(mk.fmt(450_000, "INR"), "₹4.5 L")
        self.assertEqual(mk.fmt(2_500_000_000), "$2.5B")

    def test_markdown_lists_sources(self):
        md = mk.to_markdown(EX, mk.size(EX))
        self.assertIn("## Sources", md)
        self.assertIn("| TAM |", md)


if __name__ == "__main__":
    unittest.main()
