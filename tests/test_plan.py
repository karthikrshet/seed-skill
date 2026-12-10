import copy
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from tests._load import load, read_json, write_json

plan = load("seed-plan", "plan.py")
model = load("seed-model", "model.py")
market = load("seed-market", "market.py")
COMPANY = read_json(plan.EXAMPLE)


def outputs():
    rows, s = model.run(read_json(model.EXAMPLE))
    return {"summary": s, "months": rows}, market.size(read_json(market.EXAMPLE))


class Plan(unittest.TestCase):
    def test_all_checks_pass_on_example(self):
        m, mk = outputs()
        res = plan.cross_checks(COMPANY, m, mk)
        self.assertTrue(res)
        self.assertTrue(all(ok for ok, _ in res), res)

    def test_raise_mismatch(self):
        m, mk = outputs()
        c = copy.deepcopy(COMPANY)
        c["raise"] = 2_000_000
        self.assertTrue(any(not ok and "model raises" in msg for ok, msg in plan.cross_checks(c, m, mk)))

    def test_revenue_above_som(self):
        m, mk = outputs()
        mk["som"] = [1, 1, 1]
        self.assertTrue(any(not ok and "exceeds the SOM" in msg for ok, msg in plan.cross_checks(COMPANY, m, mk)))

    def test_traction_claim_mismatch(self):
        metrics = {"kpis": [{"name": "Paying subscribers", "values": {"2026-11": 300}}]}
        res = plan.cross_checks(COMPANY, None, None, metrics)
        self.assertTrue(any(not ok and "metrics say 300" in msg for ok, msg in res))

    def test_todo_section_fails(self):
        c = copy.deepcopy(COMPANY)
        c["gtm"] = "TODO"
        self.assertTrue(any(not ok and "Go-to-market" in msg for ok, msg in plan.cross_checks(c, None, None)))

    def test_build_has_nine_sections(self):
        m, mk = outputs()
        md = plan.build(COMPANY, m, mk, None)
        for _, title in plan.SECTIONS:
            self.assertIn("## " + title, md)
        self.assertIn("not a forecast", md)

    def test_check_cli_exit(self):
        with tempfile.TemporaryDirectory() as d:
            c = copy.deepcopy(COMPANY)
            c["raise"] = 5
            c["use_of_funds"] = {"x": 5}
            write_json(os.path.join(d, "company.json"), c)
            m, _ = outputs()
            write_json(os.path.join(d, "model.json"), m)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(plan.main(["check", "--dir", d]), 1)


if __name__ == "__main__":
    unittest.main()
