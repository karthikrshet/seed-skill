import datetime as dt
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from tests._load import fixture, load, read_text, write_json

o = load("seed-outreach", "outreach.py")
CONF = {"sender_name": "Karthik Shet", "sender_email": "k@example.com", "company": "Tiffinly",
        "one_liner": "home-cooked meal subscriptions", "raise": "$1M", "daily_cap": 2}
RANKED = [{"name": "Asha Menon", "firm": "Banyan", "email": "asha@example.com", "score": 90, "why": ["sector +30: foodtech"]},
          {"name": "Rohan Iyer", "firm": "Northgate", "email": "rohan@example.com", "score": 70, "why": []},
          {"name": "Dana W", "firm": "Lantern", "email": "dana@example.com", "score": 50, "why": []},
          {"name": "No Email", "firm": "X", "email": "", "score": 99, "why": []}]


class Classify(unittest.TestCase):
    def test_labels(self):
        cases = {
            "Thursday 10am works for me.": "meeting",
            "Happy to chat, send me some times": "meeting",
            "Thanks, but this is not a fit for our fund.": "passed",
            "Please remove me from your list": "unsubscribed",
            "Delivery has failed to these recipients": "bounced",
            "I am out of office until Monday": "out_of_office",
            "What's your take rate?": "question",
            "Interested, send the deck": "interested",
        }
        for text, label in cases.items():
            self.assertEqual(o.classify(text), label, text)

    def test_ignores_quoted_history(self):
        self.assertEqual(o.classify(read_text(fixture("reply-meeting.txt"))), "meeting")
        self.assertEqual(o.classify("Not for us.\n\nOn Mon, X wrote:\n> happy to chat"), "passed")


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)
        os.makedirs("seed/outreach")
        write_json("seed/outreach/config.json", CONF)
        write_json("seed/investors.json", RANKED)
        self.run_cli("import", "seed/investors.json")

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = o.main(list(args))
        return code, buf.getvalue()

    def pipe(self):
        with open(o.PIPE) as fh:
            return json.load(fh)

    def test_import_skips_missing_email(self):
        self.assertEqual(len(self.pipe()["investors"]), 3)

    def test_daily_cap_and_highest_score_first(self):
        self.run_cli("draft")
        drafted = [i for i in self.pipe()["investors"].values() if i["status"] == "drafted"]
        self.assertEqual(len(drafted), 2)
        self.assertEqual({i["name"] for i in drafted}, {"Asha Menon", "Rohan Iyer"})

    def test_drafts_carry_name_and_opt_out(self):
        self.run_cli("draft")
        for i in self.pipe()["investors"].values():
            for t in i["thread"]:
                self.assertIn(o.OPT_OUT, t["body"])
                self.assertIn("Karthik Shet", t["body"])

    def test_cannot_send_unapproved(self):
        self.run_cli("draft")
        iid = next(k for k, v in self.pipe()["investors"].items() if v["status"] == "drafted")
        code, out = self.run_cli("sent", iid)
        self.assertEqual(code, 1)
        self.assertIn("not in an approved batch", out)

    def flow_to_contacted(self):
        _, out = self.run_cli("draft", "--today", "2026-12-10")
        batch = out.split(" in ")[1].split(".")[0]
        self.run_cli("approve", batch)
        iid = next(k for k, v in self.pipe()["investors"].items() if v["name"] == "Asha Menon")
        self.assertEqual(self.run_cli("sent", iid, "--date", "2026-12-10")[0], 0)
        return iid

    def test_followups_business_days_and_max(self):
        iid = self.flow_to_contacted()
        _, out = self.run_cli("due", "--today", "2026-12-14")
        self.assertIn("no follow-ups due", out)            # Thu + 3 business days = Tue 15th
        _, out = self.run_cli("due", "--today", "2026-12-15")
        self.assertIn("follow-up 1", out)
        inv = self.pipe()["investors"][iid]
        self.assertEqual(inv["followups"], 1)

    def test_pass_closes_thread(self):
        iid = self.flow_to_contacted()
        with open("r.txt", "w") as fh:
            fh.write("Thanks, but we'll pass on this one.")
        self.run_cli("reply", iid, "r.txt")
        self.assertEqual(self.pipe()["investors"][iid]["status"], "passed")
        _, out = self.run_cli("due", "--today", "2027-01-30")
        self.assertNotIn("Asha", out)

    def test_invite_ics(self):
        iid = self.flow_to_contacted()
        self.run_cli("invite", iid, "2026-12-17 10:00", "--tz", "Asia/Kolkata", "--minutes", "30")
        with open(os.path.join(o.DIR, "invite-%s.ics" % iid), newline="") as fh:
            ics = fh.read()
        self.assertIn("DTSTART;TZID=Asia/Kolkata:20261217T100000", ics)
        self.assertIn("DTEND;TZID=Asia/Kolkata:20261217T103000", ics)
        self.assertTrue(ics.endswith("\r\n"))
        self.assertTrue(all(len(l.encode()) <= 75 for l in ics.split("\r\n")))


class Reporting(Pipeline):
    def test_status_json(self):
        self.flow_to_contacted()
        _, out = self.run_cli("status", "--json")
        data = json.loads(out)
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["contacted"], 1)
        self.assertEqual(data["reply_rate"], 0.0)

    def test_export_csv(self):
        self.flow_to_contacted()
        self.run_cli("export", "p.csv")
        with open("p.csv", newline="") as fh:
            rows = fh.read().splitlines()
        self.assertTrue(rows[0].startswith("id,name,firm"))
        self.assertEqual(len(rows), 4)


class Helpers(unittest.TestCase):
    def test_business_days(self):
        self.assertEqual(o.add_business_days(dt.date(2026, 12, 11), 1), dt.date(2026, 12, 14))  # Fri -> Mon

    def test_ics_escape(self):
        self.assertEqual(o.ics_escape("a,b;c"), r"a\,b\;c")


if __name__ == "__main__":
    unittest.main()
