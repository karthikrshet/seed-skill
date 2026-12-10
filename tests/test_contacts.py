import csv
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from tests._load import fixture, load, read_text

ct = load("seed-contacts", "contacts.py")
PAGE = read_text(fixture("fund-contact.html"))
BASE = "https://fundexample.vc/"


class Extract(unittest.TestCase):
    def setUp(self):
        self.found = ct.extract(PAGE, BASE)
        self.emails = {e["email"] for e in self.found["emails"]}

    def test_mailto_and_text_emails(self):
        self.assertIn("pitch@fundexample.vc", self.emails)
        self.assertIn("hello@fundexample.vc", self.emails)

    def test_obfuscated_email(self):
        self.assertIn("media@fundexample.vc", self.emails)

    def test_junk_filtered(self):
        self.assertNotIn("noreply@fundexample.vc", self.emails)
        self.assertFalse(any("png" in e for e in self.emails))

    def test_forms_found(self):
        urls = {f["url"] for f in self.found["forms"]}
        self.assertIn("https://fundexample.vc/apply", urls)
        self.assertIn("https://form.typeform.com/to/AbC123", urls)

    def test_contact_page_and_no_linkedin(self):
        self.assertEqual([c["url"] for c in self.found["contact_pages"]], ["https://fundexample.vc/contact"])
        self.assertFalse(any("linkedin" in f["url"] for f in self.found["forms"]))

    def test_every_result_has_a_source(self):
        for kind in ("emails", "forms", "contact_pages"):
            for item in self.found[kind]:
                self.assertTrue(item["source"].startswith("https://"))


class Ranking(unittest.TestCase):
    def test_pitch_address_first_and_firm_domain_first(self):
        emails = [{"email": e, "source": BASE} for e in
                  ("info@fundexample.vc", "someone@gmail.com", "pitch@fundexample.vc", "hello@fundexample.vc")]
        ranked = [e["email"] for e in ct.rank_emails(emails, "www.fundexample.vc")]
        self.assertEqual(ranked[0], "pitch@fundexample.vc")
        self.assertEqual(ranked[-1], "someone@gmail.com")

    def test_best_route_prefers_form(self):
        found = ct.merge([ct.extract(PAGE, BASE)])
        found["emails"] = ct.rank_emails(found["emails"], "fundexample.vc")
        self.assertEqual(ct.best_route(found)[0], "form")
        found["forms"] = []
        self.assertEqual(ct.best_route(found)[:2], ("email", "pitch@fundexample.vc"))

    def test_registrable_domain(self):
        self.assertEqual(ct.registrable("www.fund.co.in"), "fund.co.in")
        self.assertEqual(ct.registrable("team.fund.vc"), "fund.vc")


class Crawl(unittest.TestCase):
    def test_crawl_respects_robots_and_merges(self):
        pages = {"https://fundexample.vc/": PAGE,
                 "https://fundexample.vc/contact": "<p>Deals: deals@fundexample.vc</p>"}

        def fetcher(url):
            if url in pages:
                return pages[url]
            raise OSError("404")

        def robots(url):
            return not url.endswith("/team")

        found = ct.crawl("https://fundexample.vc", delay=0, fetcher=fetcher, robots=robots)
        emails = [e["email"] for e in found["emails"]]
        self.assertEqual(emails[0], "deals@fundexample.vc")  # role ranking: deals before hello
        self.assertTrue(any("robots.txt" in e for e in found["errors"]))
        self.assertEqual(len(found["visited"]), 2)

    def test_enrich_keeps_existing_email_and_fills_missing(self):
        rows = [{"name": "A", "email": "a@fund.vc", "source_url": "https://x.vc"},
                {"name": "B", "email": "", "source_url": "https://fundexample.vc"},
                {"name": "C", "email": "", "source_url": ""}]

        def fake_crawl(site):
            return {"emails": [{"email": "pitch@fundexample.vc", "source": site}], "forms": [], "contact_pages": []}

        out = ct.enrich(rows, crawl_fn=fake_crawl)
        self.assertEqual(out[0]["contact"], "a@fund.vc")
        self.assertEqual(out[1]["email"], "pitch@fundexample.vc")
        self.assertEqual(out[1]["contact_source"], "https://fundexample.vc")
        self.assertEqual(out[2]["contact_route"], "")


class Cli(unittest.TestCase):
    def test_find_from_file(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(ct.main(["find", "--from-file", fixture("fund-contact.html"), "--base", BASE]), 0)
        self.assertIn("best route: form", buf.getvalue())

    def test_check_syntax(self):
        self.assertFalse(ct.check_email("not-an-email")["valid_syntax"])
        self.assertTrue(ct.check_email("pitch@fundexample.vc")["valid_syntax"])

    def test_enrich_cli_writes_csv(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "inv.csv")
            with open(src, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["name", "email", "source_url"])
                w.writerow(["A", "a@fund.vc", ""])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ct.main(["enrich", src]), 0)
            self.assertTrue(os.path.exists(os.path.join(d, "inv-contacts.csv")))


if __name__ == "__main__":
    unittest.main()


class Subdomains(unittest.TestCase):
    def test_form_on_subdomain_with_camel_case_path(self):
        page = '<a href="https://go.fundexample.vc/WebsiteForm">GET SUPPORT</a> <a href="https://fundexample.vc/contact">Contact</a>'
        found = ct.extract(page, "https://www.fundexample.vc/")
        self.assertEqual([f["url"] for f in found["forms"]], ["https://go.fundexample.vc/WebsiteForm"])
        self.assertEqual([c["url"] for c in found["contact_pages"]], ["https://fundexample.vc/contact"])

    def test_other_domains_are_not_the_firms_forms(self):
        found = ct.extract('<a href="https://otherfund.vc/apply">Apply</a>', "https://fundexample.vc/")
        self.assertEqual(found["forms"], [])
