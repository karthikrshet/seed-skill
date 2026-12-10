import io
import unittest
from contextlib import redirect_stdout
from fractions import Fraction

from tests._load import fixture, load, read_text

t = load("seed-terms", "terms.py")


class Parsing(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(t.parse_amount("1.5m"), 1500000)
        self.assertEqual(t.parse_amount("$1,500,000"), 1500000)
        self.assertEqual(t.parse_amount("500k"), 500000)
        self.assertEqual(t.parse_amount("2cr"), 20000000)
        self.assertEqual(t.parse_amount("50 lakh"), 5000000)
        self.assertEqual(t.parse_amount("₹1,00,000"), 100000)

    def test_bad_amount(self):
        with self.assertRaises(ValueError):
            t.parse_amount("lots")

    def test_safe_spec(self):
        s = t.parse_safe("Northlight=500k@10m:20")
        self.assertEqual((s["name"], s["investment"], s["cap"], s["discount"], s["type"]),
                         ("Northlight", 500000, 10000000, Fraction(1, 5), "post"))
        self.assertEqual(t.parse_safe("250k@8m/pre")["type"], "pre")

    def test_uncapped_undiscounted_refused(self):
        with self.assertRaises(ValueError):
            t.parse_safe("100k")

    def test_indian_grouping(self):
        self.assertEqual(t.money(12345678, "in"), "₹1,23,45,678")
        self.assertEqual(t.money(12345678), "$12,345,678")


class PricedRound(unittest.TestCase):
    def test_pool_shuffle_no_safes(self):
        r = t.priced_round(8_000_000, 2_000_000, Fraction(1, 10), 9_000_000)
        rows = {x["holder"]: x for x in r["rows"]}
        self.assertAlmostEqual(r["investor_pct"], 0.20, places=6)
        self.assertAlmostEqual(rows["Pool top-up (pre-money)"]["pct"], 0.10, places=4)
        self.assertAlmostEqual(r["effective_pre_money"], 7_000_000, delta=1)
        self.assertAlmostEqual(r["price_per_share"], 8_000_000 / (9_000_000 + 1_285_714.2857), places=6)

    def test_post_money_safe_at_cap_owns_its_share_before_round(self):
        safe = t.parse_safe("500k@10m")
        r = t.priced_round(20_000_000, 5_000_000, Fraction(0), 9_500_000, safes=[safe])
        rows = {x["holder"]: x for x in r["rows"]}
        s = rows["SAFE (SAFE)"]["shares"]
        # cap price applies (round price is higher): 5% of capitalization incl. the SAFE
        self.assertAlmostEqual(s / (9_500_000 + s), 0.05, places=6)

    def test_discount_beats_cap_when_round_is_cheap(self):
        safe = t.parse_safe("500k@10m:20")
        r = t.priced_round(8_000_000, 2_000_000, Fraction(1, 10), 9_000_000, safes=[safe])
        row = [x for x in r["rows"] if "SAFE" in x["holder"]][0]
        self.assertAlmostEqual(row["conversion_price"], r["price_per_share"] * 0.8, places=6)

    def test_pool_already_big_enough_means_no_topup(self):
        r = t.priced_round(8_000_000, 2_000_000, Fraction(1, 20), 8_000_000, pool_unissued=1_500_000)
        self.assertEqual(r["pool_topup_shares"], 0)

    def test_rejects_impossible_pool(self):
        with self.assertRaises(ValueError):
            t.priced_round(1_000_000, 9_000_000, Fraction(95, 100), 1_000_000)


class Waterfall(unittest.TestCase):
    def classes(self, participating=False, cap=None):
        return [{"name": "Common", "shares": 8_000_000},
                {"name": "Seed", "shares": 2_000_000, "invested": 2_000_000, "participating": participating, "cap": cap}]

    def by(self, rows):
        return {r["class"]: r for r in rows}

    def test_low_exit_preference_wins(self):
        r = self.by(t.waterfall(self.classes(), 5_000_000))
        self.assertAlmostEqual(r["Seed"]["payout"], 2_000_000)
        self.assertFalse(r["Seed"]["converted"])
        self.assertAlmostEqual(r["Common"]["payout"], 3_000_000)

    def test_high_exit_converts(self):
        r = self.by(t.waterfall(self.classes(), 50_000_000))
        self.assertTrue(r["Seed"]["converted"])
        self.assertAlmostEqual(r["Seed"]["payout"], 10_000_000)

    def test_participating_double_dips(self):
        r = self.by(t.waterfall(self.classes(participating=True), 12_000_000))
        self.assertAlmostEqual(r["Seed"]["payout"], 2_000_000 + 10_000_000 * 0.2)

    def test_participation_cap(self):
        r = self.by(t.waterfall(self.classes(participating=True, cap=2), 12_000_000))
        self.assertLessEqual(r["Seed"]["payout"], 4_000_000 + 1e-6)

    def test_exit_below_preference(self):
        r = self.by(t.waterfall(self.classes(), 1_000_000))
        self.assertAlmostEqual(r["Seed"]["payout"], 1_000_000)
        self.assertAlmostEqual(r["Common"]["payout"], 0)

    def test_payouts_sum_to_exit(self):
        for ev in (1e6, 7e6, 3e7):
            rows = t.waterfall(self.classes(participating=True, cap=3), ev)
            self.assertAlmostEqual(sum(r["payout"] for r in rows), ev, places=2)


class Scanner(unittest.TestCase):
    def test_tough_sheet_flags(self):
        hits = {h["rule"] for h in t.scan(read_text(fixture("term-sheet-tough.txt")))}
        for rule in ("liq_pref_multiple", "participating", "full_ratchet", "redemption", "cumulative_div",
                     "board_control", "vesting_reset", "no_shop", "exploding"):
            self.assertIn(rule, hits)

    def test_clean_sheet_has_no_high(self):
        hits = t.scan(read_text(fixture("term-sheet-clean.txt")))
        self.assertFalse([h for h in hits if h["severity"] == "HIGH"], hits)

    def test_cli_exit_code(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(t.main(["scan", fixture("term-sheet-tough.txt")]), 3)
            self.assertEqual(t.main(["scan", fixture("term-sheet-clean.txt")]), 0)


if __name__ == "__main__":
    unittest.main()


class JsonOutput(unittest.TestCase):
    def run_json(self, args):
        import json
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(t.main(args), 0)
        return json.loads(buf.getvalue())

    def test_safe_json(self):
        out = self.run_json(["safe", "--investment", "500k", "--cap", "10m", "--json"])
        self.assertAlmostEqual(out["ownership"], 0.05)

    def test_waterfall_json(self):
        out = self.run_json(["waterfall", "--cap-table", fixture("cap-table.json"), "--exit", "5m", "--json"])
        rows = {r["class"]: r for r in out["5000000.0"]}
        self.assertAlmostEqual(rows["Seed"]["payout"], 2_000_000)

    def test_round_hides_empty_rows(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            t.main(["round", "--pre", "8m", "--raise", "2m", "--pool", "10", "--shares", "9m"])
        self.assertNotIn("Unissued pool (existing)", buf.getvalue())
