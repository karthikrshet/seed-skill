import os
import unittest

from tests._load import load, read_text

yc = load("seed-yc", "yc.py")
EX = read_text(os.path.join(os.path.dirname(yc.__file__), "yc.example.md"))


class YC(unittest.TestCase):
    def test_parse(self):
        a = yc.parse(EX)
        self.assertEqual(a["one_liner"], "Home-cooked meals, delivered daily, by subscription")
        self.assertIn("412 paying subscribers", a["progress"])

    def test_one_liner_limit(self):
        r = yc.review_answer("one_liner", "x" * 51, 3, 12, {"max_chars": 50})
        self.assertTrue(any("50-character" in i for i in r["issues"]))
        r = yc.review_answer("one_liner", "Meal subscriptions from home cooks", 3, 12, {"max_chars": 50})
        self.assertEqual(r["issues"], [])

    def test_buzzwords_and_hedges(self):
        r = yc.review_answer("what", "We believe our revolutionary AI-powered platform will disrupt food " * 3, 5, 200, {})
        text = " ".join(r["issues"])
        self.assertIn("revolutionary", text)
        self.assertIn("we believe", text)

    def test_progress_needs_number_and_timeframe(self):
        r = yc.review_answer("progress", "Lots of users love it and growth is strong", 5, 100, {"needs_number": True, "needs_timeframe": True})
        self.assertTrue(any("No numbers" in i for i in r["issues"]))
        r = yc.review_answer("progress", "We have 412 users and 18,400 dollars revenue", 5, 100, {"needs_number": True, "needs_timeframe": True})
        self.assertTrue(any("time frame" in i for i in r["issues"]))
        r = yc.review_answer("progress", "412 users, growing 21% month over month for the last 3 months", 5, 100, {"needs_number": True, "needs_timeframe": True})
        self.assertEqual(r["issues"], [])

    def test_no_competition_flag(self):
        r = yc.review_answer("competitors", "There are no competitors doing this today at all in India.", 5, 200, {"needs_names": True})
        self.assertTrue(any("no competition" in i.lower() for i in r["issues"]))

    def test_review_overall(self):
        res = yc.review(EX)
        self.assertTrue(0 <= res["overall"] <= 100)
        self.assertEqual(len(res["answers"]), len(yc.QUESTIONS))
        self.assertTrue(res["top_fixes"][0].startswith("one_liner"))

    def test_template_has_every_question(self):
        t = yc.template()
        for key, *_ in yc.QUESTIONS:
            self.assertIn("## " + key, t)


if __name__ == "__main__":
    unittest.main()


class Gate(unittest.TestCase):
    def test_min_score_exit(self):
        import io
        import tempfile
        from contextlib import redirect_stdout
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write(EX)
            path = fh.name
        try:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(yc.main(["review", path, "--min-score", "99"]), 1)
                self.assertEqual(yc.main(["review", path, "--min-score", "50"]), 0)
        finally:
            os.remove(path)
