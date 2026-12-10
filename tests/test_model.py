import copy
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from tests._load import load, read_json, write_json

m = load("seed-model", "model.py")
EX = read_json(m.EXAMPLE)


class Model(unittest.TestCase):
    def test_example_runs_36_months(self):
        rows, s = m.run(EX)
        self.assertEqual(len(rows), 36)
        self.assertEqual(rows[0]["date"], "2027-01")
        self.assertEqual(rows[-1]["date"], "2029-12")

    def test_deterministic(self):
        self.assertEqual(m.run(EX), m.run(EX))

    def test_cash_identity(self):
        rows, _ = m.run(EX)
        cash = EX["starting_cash"]
        for r in rows:
            cash += r["net"] + r["raise"]
            self.assertAlmostEqual(cash, r["cash"], delta=0.05 * r["month"])

    def test_scenarios_are_ordered(self):
        y3 = [m.run(EX, s)[1]["revenue_y3"] for s in ("bear", "base", "bull")]
        self.assertLess(y3[0], y3[1])
        self.assertLess(y3[1], y3[2])

    def test_no_raise_runs_out(self):
        a = copy.deepcopy(EX)
        a["fundraising"] = []
        _, s = m.run(a)
        self.assertIsNotNone(s["cash_out_month"])
        self.assertLess(s["runway_months"], 36)
        self.assertFalse(s["default_alive"])

    def test_breakeven_is_sticky(self):
        rows, s = m.run(EX)
        if s["breakeven_month"]:
            self.assertTrue(all(r["net"] >= 0 for r in rows[s["breakeven_month"] - 1:]))

    def test_saas_model(self):
        a = copy.deepcopy(EX)
        a["business_model"] = "saas"
        a["arpa_monthly"] = 99
        a["gross_margin_pct"] = 80
        rows, s = m.run(a)
        self.assertAlmostEqual(s["unit"]["gross_profit_per_customer_month"], 79.2)
        self.assertIsNotNone(s["burn_multiple_y1"])

    def test_ltv_capped(self):
        a = copy.deepcopy(EX)
        a["churn_monthly_pct"] = 0
        _, s = m.run(a)
        self.assertAlmostEqual(s["unit"]["ltv"], s["unit"]["gross_profit_per_customer_month"] * 60, delta=1)

    def test_validation(self):
        for bad in ({"business_model": "x"}, {"churn_monthly_pct": 120}, {"start_month": "2027/01"},
                    {"new_customer_growth_pct": [5, 5]}, {"cac": -1}):
            a = copy.deepcopy(EX)
            a.update(bad)
            with self.assertRaises(m.InputError):
                m.run(a)

    def test_sensitivity_ranked(self):
        _, rows = m.sensitivity(EX)
        spreads = [r["arr_spread"] for r in rows]
        self.assertEqual(spreads, sorted(spreads, reverse=True))

    def test_funds_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.json")
            a = copy.deepcopy(EX)
            write_json(p, a)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(["funds", "--assumptions", p]), 0)
            a["use_of_funds"]["buffer"] += 5000
            write_json(p, a)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(["funds", "--assumptions", p]), 1)

    def test_write_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "assumptions.json")
            write_json(p, EX)
            with redirect_stdout(io.StringIO()):
                m.main(["run", "--assumptions", p, "--write"])
            self.assertTrue(os.path.exists(os.path.join(d, "model.json")))
            self.assertTrue(os.path.exists(os.path.join(d, "model.csv")))

    def test_missing_file(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(m.main(["run", "--assumptions", "/nonexistent/a.json"]), 2)


if __name__ == "__main__":
    unittest.main()


class Formatting(unittest.TestCase):
    def test_inr_grouping(self):
        self.assertEqual(m.fmt(12345678, "INR"), "₹1,23,45,678")
        self.assertEqual(m.fmt(999, "INR"), "₹999")
        self.assertEqual(m.fmt(-1500, "USD"), "-$1,500")
