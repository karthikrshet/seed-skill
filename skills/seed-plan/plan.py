#!/usr/bin/env python3
"""seed-plan: assemble the business plan from your own words and the other tools' outputs,
then cross-check every number so the plan, the model and the deck tell the same story.

    python3 plan.py init                 # write seed/company.json from the example
    python3 plan.py build [--write]      # seed/plan.md
    python3 plan.py check                # only the cross-checks; exit 1 when one fails

Reads: seed/company.json (required), seed/model.json, seed/market-result.json, seed/scout.json
Sections: 1 Summary, 2 Problem, 3 Solution, 4 Market, 5 Competition, 6 Business model,
          7 Go-to-market, 8 Team, 9 Financials and the ask

Cross-checks
  - raise in company.json equals the model's fundraising total
  - use of funds adds up to the raise
  - year-3 revenue below the SOM (you cannot sell more than the market you can reach)
  - a traction claim in the text ("412 subscribers") matches metrics.json when present
  - every section has content (no TODO left)
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "company.example.json")
SECTIONS = [("summary", "Summary"), ("problem", "Problem"), ("solution", "Solution"), ("market", "Market"),
            ("competition", "Competition"), ("business_model", "Business model"), ("gtm", "Go-to-market"),
            ("team", "Team"), ("financials", "Financials and the ask")]


def load(path):
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return None


def money(x, cur="USD"):
    sym = "₹" if cur == "INR" else "$"
    x = float(x)
    for d, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= d:
            return "%s%.1f%s" % (sym, x / d, s)
    return "%s%.0f" % (sym, x)


def cross_checks(c, model, market, metrics=None):
    res = []
    cur = c.get("currency", "USD")
    raise_amt = c.get("raise")
    if model and raise_amt:
        months = model.get("months") or []
        model_raise = sum(m.get("raise", 0) for m in months)
        ok = abs(model_raise - raise_amt) < 1
        res.append((ok, "raise %s matches the model (%s)" % (money(raise_amt, cur), money(model_raise, cur)) if ok
                    else "raise %s but the model raises %s" % (money(raise_amt, cur), money(model_raise, cur))))
    uof = c.get("use_of_funds")
    if uof and raise_amt:
        tot = sum(uof.values())
        ok = abs(tot - raise_amt) < 1
        res.append((ok, "use of funds adds up" if ok else "use of funds totals %s, not %s" % (money(tot, cur), money(raise_amt, cur))))
    if model and market and market.get("som"):
        y3 = model["summary"]["revenue_y3"]
        som = market["som"][1]
        ok = y3 <= som
        res.append((ok, "year-3 revenue %s is within the SOM %s" % (money(y3, cur), money(som, cur)) if ok
                    else "year-3 revenue %s exceeds the SOM %s" % (money(y3, cur), money(som, cur))))
    if metrics:
        text = json.dumps(c)
        for k in metrics.get("kpis", []):
            vals = k.get("values", {})
            if not vals:
                continue
            latest = vals[sorted(vals)[-1]]
            m = re.search(r"(\d[\d,]*)\s+(?:[a-z-]+\s+){0,2}" + re.escape(k["name"].lower().split()[-1]) + r"\b", text.lower())
            if m:
                claimed = float(m.group(1).replace(",", ""))
                ok = abs(claimed - latest) <= max(1, latest * 0.02)
                res.append((ok, "%s claim %s matches metrics (%s)" % (k["name"], int(claimed), latest) if ok
                            else "%s: plan says %s, metrics say %s" % (k["name"], int(claimed), latest)))
    for key, title in SECTIONS:
        val = c.get(key)
        if key in ("market", "competition", "financials"):
            continue  # filled from tools when missing
        if not val or "TODO" in str(val):
            res.append((False, "section '%s' is empty or has a TODO" % title))
    return res


def build(c, model, market, scout):
    cur = c.get("currency", "USD")
    out = ["# %s: business plan" % c.get("company", "Company"), "", "_%s_" % c.get("one_liner", ""), ""]
    for key, title in SECTIONS:
        out += ["## %s" % title, ""]
        body = c.get(key)
        if isinstance(body, list):
            out += ["- " + x for x in body]
        elif body:
            out.append(body)
        if key == "market" and market:
            out.append("")
            out.append("| | size |\n| --- | --- |\n| TAM | %s |\n| SAM | %s |%s" % (
                money(market["tam"][1], cur), money(market["sam"][1], cur),
                "\n| SOM | %s |" % money(market["som"][1], cur) if market.get("som") else ""))
        if key == "competition" and scout:
            out.append("")
            out.append("What competitors' own users complain about (1-2 star App Store reviews):")
            out.append("")
            for e in scout:
                th = e.get("result", {}).get("themes", [])[:2]
                if th:
                    out.append("- **%s**: %s" % (e["app"].get("name"), "; ".join(
                        "%s (%.0f%% of negative reviews)" % (t["theme"], t["share"] * 100) for t in th)))
        if key == "financials" and model:
            s = model["summary"]
            u = s["unit"]
            out.append("")
            out.append("| | |\n| --- | --- |")
            out.append("| Revenue y1 / y2 / y3 | %s / %s / %s |" % (money(s["revenue_y1"], cur), money(s["revenue_y2"], cur), money(s["revenue_y3"], cur)))
            out.append("| Break-even | %s |" % ("month %d" % s["breakeven_month"] if s["breakeven_month"] else "beyond 36 months"))
            out.append("| Peak monthly burn | %s |" % money(s["peak_burn"], cur))
            out.append("| LTV : CAC | %sx (payback %s months) |" % (u["ltv_to_cac"], u["cac_payback_months"]))
            if c.get("raise"):
                out.append("")
                out.append("**The ask:** %s %s." % (money(c["raise"], cur), c.get("instrument", "seed round")))
            if c.get("use_of_funds"):
                tot = sum(c["use_of_funds"].values())
                out.append("")
                for k, v in c["use_of_funds"].items():
                    out.append("- %s: %s (%.0f%%)" % (k, money(v, cur), v / tot * 100))
        out.append("")
    out.append("_Projections are from our own assumptions, not a forecast._")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Business plan builder")
    ap.add_argument("cmd", choices=["init", "build", "check"])
    ap.add_argument("--dir", default="seed")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true", help="check: print the results as JSON")
    a = ap.parse_args(argv)
    path = os.path.join(a.dir, "company.json")
    if a.cmd == "init":
        if os.path.exists(path):
            print("%s exists" % path, file=sys.stderr)
            return 1
        os.makedirs(a.dir, exist_ok=True)
        with open(EXAMPLE) as s, open(path, "w") as d:
            d.write(s.read())
        print("wrote %s" % path)
        return 0
    c = load(path)
    if not c:
        print("error: no %s (run init)" % path, file=sys.stderr)
        return 2
    model, market = load(os.path.join(a.dir, "model.json")), load(os.path.join(a.dir, "market-result.json"))
    scout, metrics = load(os.path.join(a.dir, "scout.json")), load(os.path.join(a.dir, "metrics.json"))
    checks = cross_checks(c, model, market, metrics)
    if a.cmd == "check" and a.json:
        print(json.dumps({"ok": all(ok for ok, _ in checks), "checks": [{"ok": ok, "message": m} for ok, m in checks]}, indent=2))
        return 0 if all(ok for ok, _ in checks) else 1
    if a.cmd == "build":
        text = build(c, model, market, scout)
        print(text)
        if a.write:
            with open(os.path.join(a.dir, "plan.md"), "w") as fh:
                fh.write(text)
    print("Cross-checks:", file=sys.stderr if a.cmd == "build" else sys.stdout)
    for ok, msg in checks:
        print("  [%s] %s" % ("ok" if ok else "FAIL", msg), file=sys.stderr if a.cmd == "build" else sys.stdout)
    return 1 if (a.cmd == "check" and not all(ok for ok, _ in checks)) else 0


if __name__ == "__main__":
    sys.exit(main())
