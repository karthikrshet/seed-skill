import datetime as dt
import os
import unittest

from tests._load import fixture, load, read_json

inv = load("seed-investors", "investors.py")
HERE = os.path.join(os.path.dirname(inv.__file__))
ROWS = inv.load_csv(os.path.join(HERE, "investors.example.csv"))
PROFILE = read_json(os.path.join(HERE, "profile.example.json"))
TODAY = dt.date(2026, 12, 10)


class Investors(unittest.TestCase):
    def test_rank_order_and_tiers(self):
        r = inv.rank(ROWS, PROFILE, today=TODAY)
        self.assertEqual(r[0]["name"], "Asha Menon")
        self.assertEqual(r[0]["tier"], "A")
        self.assertEqual([x["rank"] for x in r], list(range(1, len(r) + 1)))
        scores = [x["score"] for x in r]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_every_point_explained(self):
        for x in inv.rank(ROWS, PROFILE, today=TODAY):
            self.assertTrue(x["why"])

    def test_conflict_and_source_penalties(self):
        meera = [x for x in inv.rank(ROWS, PROFILE, today=TODAY) if x["name"] == "Meera Kapoor"][0]
        self.assertTrue(any(w.startswith("conflict") for w in meera["why"]))
        self.assertTrue(any(w.startswith("no source") for w in meera["why"]))

    def test_score_bounds(self):
        s, _ = inv.score({"name": "x", "firm": "y"}, {}, TODAY)
        self.assertGreaterEqual(s, 0)
        self.assertLessEqual(s, 100)

    def test_sector_word_boundary(self):
        s1, why = inv.score({"sectors": "consumerism studies", "source_url": "http://x"}, {"sectors": ["consumer"]}, TODAY)
        self.assertFalse(any(w.startswith("sector") for w in why))

    def test_amounts(self):
        self.assertEqual(inv.parse_amount("750k"), 750000)
        self.assertEqual(inv.parse_amount("2m"), 2000000)
        self.assertEqual(inv.parse_amount("1cr"), 10000000)
        self.assertIsNone(inv.parse_amount(""))

    def test_check_finds_issues(self):
        issues = inv.check(ROWS + [dict(ROWS[0])], today=TODAY)
        self.assertTrue(any("duplicates" in i for i in issues))
        self.assertTrue(any("no source URL" in i for i in issues))
        self.assertTrue(any("over 2 years" in i for i in issues))

    def test_edgar_parser(self):
        rows = inv.parse_edgar(read_json(fixture("edgar.json")))
        self.assertEqual(rows[0]["entity"], "Example Seed Fund II, L.P.")
        self.assertIn("CIK=0001999999", rows[0]["url"])

    def test_edgar_requires_user_agent(self):
        old = os.environ.pop("SEC_USER_AGENT", None)
        try:
            with self.assertRaises(ValueError):
                inv.edgar("seed fund")
        finally:
            if old:
                os.environ["SEC_USER_AGENT"] = old


if __name__ == "__main__":
    unittest.main()


class Cli(unittest.TestCase):
    def test_check_exit_code_and_csv_out(self):
        import io
        import tempfile
        from contextlib import redirect_stdout
        csv_path = os.path.join(HERE, "investors.example.csv")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(inv.main(["check", csv_path]), 1)  # the example has a row with no source
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "ranked.csv")
            with redirect_stdout(io.StringIO()):
                inv.main(["rank", csv_path, "--profile", os.path.join(HERE, "profile.example.json"),
                          "--today", "2026-12-10", "--csv-out", out])
            with open(out, newline="", encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            self.assertTrue(lines[1].startswith("1,A,"))
