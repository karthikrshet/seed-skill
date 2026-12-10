import os
import re
import tempfile
import unittest
import io
from contextlib import redirect_stdout

from tests._load import load, read_json, read_text, write_json

deck = load("seed-deck", "deck.py")
plan = load("seed-plan", "plan.py")
model = load("seed-model", "model.py")


class Deck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        write_json(os.path.join(self.d, "company.json"), read_json(plan.EXAMPLE))
        rows, s = model.run(read_json(model.EXAMPLE))
        write_json(os.path.join(self.d, "model.json"), {"summary": s, "months": rows})

    def tearDown(self):
        self.tmp.cleanup()

    def test_twelve_slides_and_lint_clean(self):
        slides, _ = deck.slides_from(self.d)
        self.assertEqual(len(slides), 12)
        self.assertEqual(deck.lint(slides), [])

    def test_self_contained_html(self):
        out = os.path.join(self.d, "deck.html")
        with redirect_stdout(io.StringIO()):
            deck.main(["build", "--dir", self.d, "--out", out])
        html = read_text(out)
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertEqual(html.count('class="slide"'), 12)
        self.assertIsNone(re.search(r'(src|href)="https?://', html))
        self.assertIn("@media print", html)

    def test_escapes_html(self):
        c = read_json(plan.EXAMPLE)
        c["company"] = "<script>x</script>"
        write_json(os.path.join(self.d, "company.json"), c)
        slides, c2 = deck.slides_from(self.d)
        self.assertNotIn("<script>x", deck.render(slides, c2))

    def test_lint_flags(self):
        slides = [{"key": "market", "title": "Market", "bullets": ["big"]},
                  {"key": "problem", "title": "P", "bullets": ["word " * 70]}]
        issues = " ".join(deck.lint(slides))
        self.assertIn("no number", issues)
        self.assertIn("under 60", issues)

    def test_money(self):
        self.assertEqual(deck.money(1_500_000), "$1.5M")
        self.assertEqual(deck.money(2_000_000), "$2M")


if __name__ == "__main__":
    unittest.main()
