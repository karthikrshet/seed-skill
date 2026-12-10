#!/usr/bin/env python3
"""seed-dataroom: build the data room investors ask for, and say what is missing.

    python3 dataroom.py init [--region us|in] [--stage seed|series-a] [--root seed/dataroom]
    python3 dataroom.py check [--region us|in] [--stage seed] [--root seed/dataroom] [--json]
    python3 dataroom.py index [--root seed/dataroom]        # INDEX.md listing every file

check scans the folders and matches files to checklist items by keywords in the file name,
then reports a completeness score weighted by priority (must 3, should 2, nice 1), lists what
is missing, flags financials older than 90 days, and flags files that look like secrets
(.env, private keys) that should never go into a data room.
Exit codes: 0 ok, 1 below --min-score, 2 bad input.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys

W = {"must": 3, "should": 2, "nice": 1}

# (folder, item, priority, keywords, stages, regions)
CHECKLIST = [
    ("01-company", "Certificate of incorporation", "must", ["incorporation", "coi", "certificate"], "all", "all"),
    ("01-company", "Charter / bylaws", "must", ["charter", "bylaws", "articles"], "all", "us"),
    ("01-company", "MOA and AOA", "must", ["moa", "aoa", "memorandum", "articles"], "all", "in"),
    ("01-company", "DPIIT startup recognition", "should", ["dpiit", "startup india", "recognition"], "all", "in"),
    ("01-company", "PAN, TAN and GST registration", "must", ["pan", "tan", "gst"], "all", "in"),
    ("01-company", "EIN letter", "should", ["ein", "irs"], "all", "us"),
    ("01-company", "Board minutes and resolutions", "should", ["minutes", "resolution", "board"], "all", "all"),
    ("02-cap-table", "Cap table (fully diluted)", "must", ["cap table", "captable", "cap-table", "shareholding"], "all", "all"),
    ("02-cap-table", "SAFEs / convertible notes / CCPS", "must", ["safe", "convertible", "note", "ccps", "isafe"], "all", "all"),
    ("02-cap-table", "ESOP plan and grants", "should", ["esop", "option", "stock plan", "grant"], "all", "all"),
    ("02-cap-table", "83(b) elections", "should", ["83b", "83(b)"], "all", "us"),
    ("02-cap-table", "Share certificates / register of members", "should", ["certificate", "register", "members", "sh-"], "all", "in"),
    ("02-cap-table", "FEMA filings (FC-GPR) for foreign investment", "should", ["fc-gpr", "fcgpr", "fema", "rbi"], "all", "in"),
    ("02-cap-table", "Valuation report", "must", ["valuation", "409a", "dcf", "merchant banker", "registered valuer"], "all", "all"),
    ("03-team", "Founder agreements and vesting", "must", ["founder", "vesting", "shareholders agreement", "sha"], "all", "all"),
    ("03-team", "IP assignment from founders and employees", "must", ["ip assignment", "piia", "ciia", "invention", "assignment"], "all", "all"),
    ("03-team", "Employment and contractor agreements", "should", ["employment", "offer", "contractor", "consultant"], "all", "all"),
    ("03-team", "Org chart and hiring plan", "nice", ["org chart", "orgchart", "hiring"], "all", "all"),
    ("04-financials", "Financial model", "must", ["model", "projection", "forecast"], "all", "all"),
    ("04-financials", "Monthly P&L / management accounts", "must", ["p&l", "pnl", "income statement", "management accounts", "mis"], "all", "all"),
    ("04-financials", "Bank statements (last 6 months)", "should", ["bank", "statement"], "all", "all"),
    ("04-financials", "Audited financials", "should", ["audit", "audited"], "series-a", "all"),
    ("04-financials", "Tax filings", "should", ["tax", "itr", "gstr", "1120", "tds"], "all", "all"),
    ("05-product", "Pitch deck", "must", ["deck", "pitch"], "all", "all"),
    ("05-product", "Product demo / screenshots", "should", ["demo", "screenshot", "video", "walkthrough"], "all", "all"),
    ("05-product", "Technical architecture", "nice", ["architecture", "tech stack", "system design"], "all", "all"),
    ("05-product", "Product roadmap", "nice", ["roadmap"], "all", "all"),
    ("06-traction", "KPI dashboard / metrics", "must", ["metrics", "kpi", "dashboard", "cohort"], "all", "all"),
    ("06-traction", "Customer contracts / LOIs", "should", ["contract", "loi", "letter of intent", "msa", "pilot"], "all", "all"),
    ("06-traction", "Customer references", "nice", ["reference", "testimonial", "case study"], "all", "all"),
    ("07-legal", "IP: trademarks, patents, domains", "should", ["trademark", "patent", "domain", "ip"], "all", "all"),
    ("07-legal", "Material contracts", "should", ["agreement", "contract", "lease", "vendor"], "all", "all"),
    ("07-legal", "Privacy policy and terms; data protection", "should", ["privacy", "terms", "dpdp", "gdpr", "dpa"], "all", "all"),
    ("07-legal", "Litigation statement", "nice", ["litigation", "disputes", "legal proceedings"], "all", "all"),
    ("07-legal", "Licences and regulatory approvals", "nice", ["licence", "license", "fssai", "approval", "permit"], "all", "all"),
]
SECRET = re.compile(r"(^\.env|\.pem$|\.key$|id_rsa|secret|credential|password)", re.I)
FINANCIAL_FOLDER = "04-financials"
STALE_DAYS = 90


def items(region, stage):
    return [c for c in CHECKLIST if c[5] in ("all", region) and (c[4] == "all" or c[4] == stage)]


def norm(name):
    return re.sub(r"[_\-.]+", " ", name.lower())


def has_kw(name, kw):
    """Word-boundary keyword match, so 'pan' does not match 'company'."""
    return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", norm(name)) is not None


def scan(root, region="us", stage="seed", today=None):
    today = today or dt.date.today()
    files = []
    for dp, _, fns in os.walk(root):
        for fn in fns:
            if fn.startswith(".") and not fn.startswith(".env"):
                continue
            if fn in ("INDEX.md", "README.md"):
                continue
            p = os.path.join(dp, fn)
            files.append((os.path.relpath(p, root), os.path.getmtime(p)))
    results, got, need = [], 0, 0
    for folder, item, prio, kws, _, _ in items(region, stage):
        need += W[prio]
        matches = [f for f, _ in files if f.split(os.sep)[0] == folder
                   and any(has_kw(os.path.basename(f), k) for k in kws)]
        if not matches:  # a file filed in the wrong folder still counts, but only on long keywords
            matches = [f for f, _ in files if any(len(k) > 3 and has_kw(os.path.basename(f), k) for k in kws)]
        if matches:
            got += W[prio]
        results.append({"folder": folder, "item": item, "priority": prio, "present": bool(matches), "files": matches[:3]})
    warnings = []
    for f, mt in files:
        if SECRET.search(os.path.basename(f)):
            warnings.append("Remove %s: it looks like a secret and must never be in a data room." % f)
        if f.startswith(FINANCIAL_FOLDER) and (today - dt.date.fromtimestamp(mt)).days > STALE_DAYS:
            warnings.append("%s is older than %d days: refresh it." % (f, STALE_DAYS))
    return {"score": round(100 * got / need) if need else 0, "items": results, "warnings": warnings, "files": len(files)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Data room builder")
    ap.add_argument("cmd", choices=["init", "check", "index"])
    ap.add_argument("--root", default="seed/dataroom")
    ap.add_argument("--region", choices=["us", "in"], default="us")
    ap.add_argument("--stage", choices=["seed", "series-a"], default="seed")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--min-score", type=int, help="check: exit 1 when completeness is below this")
    a = ap.parse_args(argv)
    if a.cmd == "init":
        made = 0
        for folder, *_ in items(a.region, a.stage):
            p = os.path.join(a.root, folder)
            if not os.path.isdir(p):
                os.makedirs(p)
                made += 1
        with open(os.path.join(a.root, "README.md"), "w") as fh:
            fh.write("# Data room\n\nChecklist (%s, %s):\n\n" % (a.region, a.stage))
            for folder, item, prio, *_ in items(a.region, a.stage):
                fh.write("- [%s] %s/ %s\n" % (prio, folder, item))
        print("created %d folders under %s with a checklist README" % (made, a.root))
        return 0
    if not os.path.isdir(a.root):
        print("error: no data room at %s (run init)" % a.root, file=sys.stderr)
        return 2
    if a.cmd == "index":
        lines = ["# Index", ""]
        for dp, _, fns in sorted(os.walk(a.root)):
            for fn in sorted(fns):
                if fn not in ("INDEX.md",):
                    lines.append("- %s" % os.path.relpath(os.path.join(dp, fn), a.root))
        with open(os.path.join(a.root, "INDEX.md"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        print("wrote %s/INDEX.md" % a.root)
        return 0
    r = scan(a.root, a.region, a.stage)
    below = a.min_score is not None and r["score"] < a.min_score
    if a.json:
        print(json.dumps(r, indent=2))
        return 1 if below else 0
    print("Data room completeness: %d%% (%d files)\n" % (r["score"], r["files"]))
    for prio in ("must", "should", "nice"):
        miss = [i for i in r["items"] if not i["present"] and i["priority"] == prio]
        if miss:
            print("Missing (%s):" % prio)
            for i in miss:
                print("  - %s/ %s" % (i["folder"], i["item"]))
    for w in r["warnings"]:
        print("! " + w)
    if below:
        print("below the required %d%%" % a.min_score)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
