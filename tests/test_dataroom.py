import os
import tempfile
import unittest
import io
from contextlib import redirect_stdout

from tests._load import load

dr = load("seed-dataroom", "dataroom.py")


def touch(*parts):
    os.makedirs(os.path.dirname(os.path.join(*parts)), exist_ok=True)
    open(os.path.join(*parts), "w").close()


class Dataroom(unittest.TestCase):
    def test_init_and_score(self):
        with tempfile.TemporaryDirectory() as d:
            with redirect_stdout(io.StringIO()):
                dr.main(["init", "--root", d, "--region", "in"])
            self.assertTrue(os.path.isdir(os.path.join(d, "02-cap-table")))
            self.assertEqual(dr.scan(d, "in")["score"], 0)
            touch(d, "01-company", "Certificate of Incorporation.pdf")
            touch(d, "02-cap-table", "cap-table.xlsx")
            r = dr.scan(d, "in")
            present = {i["item"] for i in r["items"] if i["present"]}
            self.assertIn("Certificate of incorporation", present)
            self.assertIn("Cap table (fully diluted)", present)
            self.assertNotIn("PAN, TAN and GST registration", present)  # "pan" must not match "company"
            self.assertGreater(r["score"], 0)

    def test_region_specific_items(self):
        us = {i[1] for i in dr.items("us", "seed")}
        india = {i[1] for i in dr.items("in", "seed")}
        self.assertIn("83(b) elections", us)
        self.assertNotIn("83(b) elections", india)
        self.assertIn("FEMA filings (FC-GPR) for foreign investment", india)
        self.assertNotIn("Audited financials", india)
        self.assertIn("Audited financials", {i[1] for i in dr.items("in", "series-a")})

    def test_secret_warning(self):
        with tempfile.TemporaryDirectory() as d:
            touch(d, ".env")
            touch(d, "07-legal", "id_rsa")
            w = " ".join(dr.scan(d)["warnings"])
            self.assertIn(".env", w)
            self.assertIn("id_rsa", w)

    def test_keyword_boundaries(self):
        self.assertTrue(dr.has_kw("PAN card.pdf", "pan"))
        self.assertFalse(dr.has_kw("company-profile.pdf", "pan"))


if __name__ == "__main__":
    unittest.main()


class Gate(unittest.TestCase):
    def test_min_score(self):
        with tempfile.TemporaryDirectory() as d:
            touch(d, "05-product", "pitch-deck.pdf")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(dr.main(["check", "--root", d, "--min-score", "90"]), 1)
                self.assertEqual(dr.main(["check", "--root", d, "--min-score", "1"]), 0)
