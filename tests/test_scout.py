import unittest

from tests._load import fixture, load, read_json

sc = load("seed-scout", "scout.py")


class Scout(unittest.TestCase):
    def setUp(self):
        self.app = read_json(fixture("scout-reviews.json"))[0]

    def test_wilson_bounds(self):
        lo, hi = sc.wilson(0, 10)
        self.assertEqual(lo, 0.0)
        lo, hi = sc.wilson(5, 10)
        self.assertLess(lo, 0.5)
        self.assertGreater(hi, 0.5)
        self.assertEqual(sc.wilson(0, 0), (0.0, 0.0))

    def test_word_boundaries(self):
        self.assertNotIn("pricing & fees", sc.themes_of("Great feedback from support"))
        self.assertIn("pricing & fees", sc.themes_of("the fees are too high"))
        self.assertIn("cancellations & no-shows", sc.themes_of("walker cancelled last minute"))

    def test_analyze_fixture(self):
        r = sc.analyze(self.app["reviews"])
        self.assertEqual(r["reviews"], 120)
        self.assertEqual(r["negative"], 80)
        themes = {t["theme"]: t for t in r["themes"]}
        self.assertIn("pricing & fees", themes)
        for t in r["themes"]:
            self.assertLessEqual(t["ci_low"], t["share"])
            self.assertGreaterEqual(t["ci_high"], t["share"])
            self.assertLessEqual(len(t["examples"]), 3)

    def test_ranked_by_lower_bound(self):
        lows = [t["ci_low"] for t in sc.analyze(self.app["reviews"])["themes"]]
        self.assertEqual(lows, sorted(lows, reverse=True))

    def test_rss_parser_skips_app_entry(self):
        rows = sc.parse_rss(read_json(fixture("scout-rss.json")))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["rating"], 1)

    def test_render(self):
        md = sc.render(self.app, sc.analyze(self.app["reviews"]))
        self.assertIn("| weak point |", md)

    def test_empty(self):
        r = sc.analyze([])
        self.assertEqual(r["negative"], 0)
        self.assertEqual(r["themes"], [])


if __name__ == "__main__":
    unittest.main()


class Cli(unittest.TestCase):
    def test_country_validation(self):
        import io
        from contextlib import redirect_stderr
        with redirect_stderr(io.StringIO()):
            self.assertEqual(sc.main(["analyze", "1", "--country", "india"]), 2)

    def test_top_limits_rows(self):
        app = read_json(fixture("scout-reviews.json"))[0]
        md = sc.render(app, sc.analyze(app["reviews"]), top=2)
        self.assertEqual(sum(1 for line in md.splitlines() if line.startswith("| ") and "---" not in line), 3)
