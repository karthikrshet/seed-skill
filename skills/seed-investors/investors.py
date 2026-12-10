#!/usr/bin/env python3
"""seed-investors: rank investors by fit, with the reasons and the source for every fact.

    python3 investors.py rank investors.csv [--profile seed/profile.json] [--top 25] [--json] [--write]
    python3 investors.py check investors.csv            # data quality: missing sources, stale deals, dupes
    python3 investors.py edgar "pre-seed fund" [--since 2025-01-01] [--json]   # recent SEC Form D fund filings

Scoring (0-100, every point explained)
  sector     30  thesis/sector keywords that match your profile's sectors (word-boundary match)
  stage      20  invests at your stage (pre-seed / seed / series-a)
  check      15  your target check sits inside their range (partial credit when close)
  geography  10  invests where you are (city, country, or "global")
  activity   15  deals in the last 18 months; 0 when no dated deal is given
  lead        5  leads rounds, when you need a lead
  warmth      5  a warm intro path exists
  penalties     -10 conflict (backs a direct competitor), -5 when no source URL is given

The finder only reads public data you or Claude collected (firm sites, press, SEC EDGAR).
It never logs in anywhere and never scrapes LinkedIn.
Exit codes: 0 ok, 1 check found issues, 2 bad input, 4 network error.
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request

FIELDS = ["name", "firm", "email", "stages", "sectors", "thesis", "check_min", "check_max",
          "geography", "last_deal_date", "recent_deals", "leads", "warm_intro", "portfolio", "source_url"]
STAGES = ["pre-seed", "seed", "series-a", "series-b"]
UA_ENV = "SEC_USER_AGENT"


def parse_amount(s):
    s = str(s or "").strip().lower().replace(",", "").replace("$", "").replace("₹", "")
    if not s:
        return None
    mult = 1
    for suf, m in (("cr", 10**7), ("l", 10**5), ("k", 10**3), ("m", 10**6), ("b", 10**9)):
        if s.endswith(suf):
            s, mult = s[: -len(suf)], m
            break
    try:
        return float(s) * mult
    except ValueError:
        return None


def words(s):
    return set(re.findall(r"[a-z0-9][a-z0-9+\-]*", (s or "").lower()))


def truthy(s):
    return str(s or "").strip().lower() in ("y", "yes", "true", "1", "lead", "leads")


def load_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError("no investors in %s" % path)
    missing = [f for f in ("name", "firm") if f not in rows[0]]
    if missing:
        raise ValueError("CSV needs columns: " + ", ".join(missing))
    return rows


def score(inv, p, today=None):
    today = today or dt.date.today()
    pts, why = 0, []
    sectors = [s.lower() for s in p.get("sectors", [])]
    text = " ".join([inv.get("sectors", ""), inv.get("thesis", ""), inv.get("portfolio", "")]).lower()
    matched = [s for s in sectors if re.search(r"(?<![a-z])" + re.escape(s) + r"(?![a-z])", text)]
    if sectors:
        sec = round(30 * min(1.0, len(matched) / max(1, min(3, len(sectors)))))
        pts += sec
        if matched:
            why.append("sector +%d: %s" % (sec, ", ".join(matched)))
    inv_stages = [s.strip().lower().replace(" ", "-") for s in re.split(r"[;,/|]", inv.get("stages", "")) if s.strip()]
    if p.get("stage") and p["stage"] in inv_stages:
        pts += 20
        why.append("stage +20: invests at %s" % p["stage"])
    elif p.get("stage") in STAGES and any(s in STAGES and abs(STAGES.index(s) - STAGES.index(p["stage"])) == 1 for s in inv_stages):
        pts += 8
        why.append("stage +8: adjacent stage")
    lo, hi, ask = parse_amount(inv.get("check_min")), parse_amount(inv.get("check_max")), p.get("target_check")
    if ask and lo is not None and hi is not None:
        if lo <= ask <= hi:
            pts += 15
            why.append("check +15: your ask fits their range")
        elif lo * 0.5 <= ask <= hi * 1.5:
            pts += 7
            why.append("check +7: near their range")
    geo = (inv.get("geography") or "").lower()
    locs = [x.lower() for x in p.get("locations", [])]
    if "global" in geo or any(l in geo for l in locs):
        pts += 10
        why.append("geography +10")
    d = inv.get("last_deal_date", "").strip()
    if d:
        try:
            days = (today - dt.date.fromisoformat(d[:10])).days
            act = 15 if days <= 180 else 10 if days <= 365 else 5 if days <= 548 else 0
            pts += act
            if act:
                why.append("activity +%d: last deal %s" % (act, d[:10]))
        except ValueError:
            pass
    if p.get("need_lead") and truthy(inv.get("leads")):
        pts += 5
        why.append("lead +5: leads rounds")
    if truthy(inv.get("warm_intro")):
        pts += 5
        why.append("warmth +5: warm intro available")
    comp = [c.lower() for c in p.get("competitors", [])]
    port = (inv.get("portfolio") or "").lower()
    conflicts = [c for c in comp if c and c in port]
    if conflicts:
        pts -= 10
        why.append("conflict -10: backs %s" % ", ".join(conflicts))
    if not (inv.get("source_url") or "").startswith("http"):
        pts -= 5
        why.append("no source -5: verify before you email")
    return max(0, min(100, pts)), why


def rank(rows, profile, top=25, today=None):
    out = []
    for r in rows:
        s, why = score(r, profile, today)
        out.append({"name": r.get("name"), "firm": r.get("firm"), "score": s, "why": why,
                    "email": r.get("email", ""), "source_url": r.get("source_url", "")})
    out.sort(key=lambda x: (-x["score"], x["firm"] or "", x["name"] or ""))
    for i, r in enumerate(out, 1):
        r["rank"] = i
        r["tier"] = "A" if r["score"] >= 70 else "B" if r["score"] >= 45 else "C"
    return out[:top]


def check(rows, today=None):
    today = today or dt.date.today()
    issues = []
    seen = {}
    for i, r in enumerate(rows, 2):
        key = ((r.get("name") or "").strip().lower(), (r.get("firm") or "").strip().lower())
        if key in seen:
            issues.append("row %d duplicates row %d (%s, %s)" % (i, seen[key], r.get("name"), r.get("firm")))
        seen[key] = i
        if not (r.get("source_url") or "").startswith("http"):
            issues.append("row %d %s: no source URL" % (i, r.get("name")))
        e = (r.get("email") or "").strip()
        if e and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", e, re.I):
            issues.append("row %d %s: email looks malformed" % (i, r.get("name")))
        d = (r.get("last_deal_date") or "").strip()
        if d:
            try:
                if (today - dt.date.fromisoformat(d[:10])).days > 730:
                    issues.append("row %d %s: last deal over 2 years ago" % (i, r.get("name")))
            except ValueError:
                issues.append("row %d %s: last_deal_date is not YYYY-MM-DD" % (i, r.get("name")))
    return issues


def edgar(query, since=None, ua=None):
    """SEC EDGAR full-text search for Form D filings (new funds announce themselves here)."""
    ua = ua or os.environ.get(UA_ENV)
    if not ua:
        raise ValueError("the SEC asks you to identify yourself: set %s='Your Name you@example.com'" % UA_ENV)
    params = {"q": '"%s"' % query, "forms": "D"}
    if since:
        params.update({"dateRange": "custom", "startdt": since, "enddt": dt.date.today().isoformat()})
    url = "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode())
    return parse_edgar(data)


def parse_edgar(data):
    out = []
    for h in data.get("hits", {}).get("hits", []):
        s = h.get("_source", {})
        names = s.get("display_names") or ["?"]
        cik = (s.get("ciks") or [""])[0]
        out.append({"entity": re.sub(r"\s*\(CIK \d+\)", "", names[0]).strip(), "filed": s.get("file_date"),
                    "location": ", ".join(x for x in (s.get("biz_locations") or [])[:1]),
                    "form": s.get("form"),
                    "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=%s&type=D" % cik if cik else ""})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rank investors by fit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rank")
    r.add_argument("csv")
    r.add_argument("--profile", default="seed/profile.json")
    r.add_argument("--top", type=int, default=25)
    r.add_argument("--json", action="store_true")
    r.add_argument("--write", action="store_true")
    r.add_argument("--today")
    r.add_argument("--csv-out", help="also write the ranked list as CSV (for a spreadsheet)")
    c = sub.add_parser("check")
    c.add_argument("csv")
    e = sub.add_parser("edgar")
    e.add_argument("query")
    e.add_argument("--since")
    e.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "edgar":
            rows = edgar(a.query, a.since)
            if a.json:
                print(json.dumps(rows, indent=2))
            for x in rows if not a.json else []:
                print("%s  %-50s %s  %s" % (x["filed"], x["entity"][:50], x["location"], x["url"]))
            return 0
        rows = load_csv(a.csv)
        if a.cmd == "check":
            issues = check(rows)
            for i in issues:
                print("- " + i)
            print("%d investors, %d issues" % (len(rows), len(issues)))
            return 1 if issues else 0
        with open(a.profile) as fh:
            profile = json.load(fh)
        today = dt.date.fromisoformat(a.today) if a.today else None
        ranked = rank(rows, profile, a.top, today)
        if a.json:
            print(json.dumps(ranked, indent=2))
        else:
            for x in ranked:
                print("%2d. [%s] %3d  %s, %s" % (x["rank"], x["tier"], x["score"], x["name"], x["firm"]))
                for w in x["why"]:
                    print("        %s" % w)
                if x["source_url"]:
                    print("        source: %s" % x["source_url"])
        if a.csv_out:
            with open(a.csv_out, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["rank", "tier", "score", "name", "firm", "email", "reasons", "source_url"])
                for x in ranked:
                    w.writerow([x["rank"], x["tier"], x["score"], x["name"], x["firm"], x["email"], "; ".join(x["why"]), x["source_url"]])
            print("wrote " + a.csv_out)
        if a.write:
            os.makedirs("seed", exist_ok=True)
            with open("seed/investors.json", "w") as fh:
                json.dump(ranked, fh, indent=2)
            print("wrote seed/investors.json")
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("network error: %s" % exc, file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
