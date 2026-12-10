#!/usr/bin/env python3
"""seed-updates: the monthly investor update, from your metrics.

    python3 update.py write [--metrics seed/metrics.json] [--month 2026-11] [--write]
    python3 update.py check [--metrics seed/metrics.json]      # data problems before you write

metrics.json
  {"company", "currency", "cash_month_end": {"2026-11": 412000, ...},
   "kpis": [{"name": "MRR", "unit": "money", "values": {"2026-10": 18200, "2026-11": 21400}, "goal": 25000}],
   "highlights": [...], "lowlights": [...], "asks": [...], "notes": {...}}

The update reports, for every KPI: this month, change vs last month, and vs goal. Burn is the
drop in cash month over month (net of any raise listed in "raises"), runway = cash / average
burn of the last 3 months. It refuses to call a month "great" in the subject line if the main KPI
fell, and warns when there are no lowlights: investors trust updates that share bad news too.
"""

import argparse
import json
import os
import sys


def months_sorted(d):
    return sorted(d)


def prev_month(m):
    y, mm = map(int, m.split("-"))
    return "%04d-%02d" % (y - (mm == 1), 12 if mm == 1 else mm - 1)


def fmt(v, unit, cur):
    if v is None:
        return "-"
    if unit == "money":
        sym = "₹" if cur == "INR" else "$"
        return ("-" if v < 0 else "") + sym + format(int(round(abs(v))), ",")
    if unit == "pct":
        return "%.1f%%" % v
    return format(int(round(v)), ",") if float(v).is_integer() else "%.2f" % v


def burn_and_runway(m, month):
    cash = m.get("cash_month_end", {})
    raises = m.get("raises", {})
    burns = []
    cur = month
    for _ in range(3):
        p = prev_month(cur)
        if cur in cash and p in cash:
            burns.append(cash[p] - cash[cur] + raises.get(cur, 0))
        cur = p
    if not burns or month not in cash:
        return None, None, None
    avg = sum(burns) / len(burns)
    runway = (cash[month] / avg) if avg > 0 else None
    return burns[0], avg, runway


def check(m):
    issues = []
    for k in m.get("kpis", []):
        vals = k.get("values", {})
        ms = months_sorted(vals)
        for a, b in zip(ms, ms[1:]):
            if prev_month(b) != a:
                issues.append("%s: gap between %s and %s" % (k["name"], a, b))
        if any(v is None or (isinstance(v, (int, float)) and v < 0 and k.get("unit") != "money") for v in vals.values()):
            issues.append("%s: empty or negative values" % k["name"])
    if not m.get("cash_month_end"):
        issues.append("no cash_month_end: runway cannot be computed")
    if not m.get("lowlights"):
        issues.append("no lowlights: add at least one honest one")
    return issues


def write(m, month=None):
    cur = m.get("currency", "USD")
    kpis = m.get("kpis", [])
    all_months = sorted({x for k in kpis for x in k.get("values", {})} | set(m.get("cash_month_end", {})))
    if not all_months:
        raise ValueError("no data")
    month = month or all_months[-1]
    p = prev_month(month)
    rows = []
    main_change = None
    for k in kpis:
        v, pv = k["values"].get(month), k["values"].get(p)
        ch = ((v - pv) / pv * 100) if (v is not None and pv) else None
        if main_change is None:
            main_change = ch
        if k.get("unit") == "pct" and v is not None and pv is not None:
            change_txt = "%+.1f pp" % (v - pv)  # percentage points, not percent of a percent
        else:
            change_txt = ("%+.1f%%" % ch) if ch is not None else "-"
        goal = k.get("goal")
        rows.append("| %s | %s | %s | %s |" % (k["name"], fmt(v, k.get("unit"), cur),
                    change_txt,
                    ("%s (%.0f%%)" % (fmt(goal, k.get("unit"), cur), v / goal * 100)) if goal and v is not None else "-"))
    burn, avg, runway = burn_and_runway(m, month)
    mood = "strong month" if (main_change or 0) >= 10 else "steady month" if (main_change or 0) >= 0 else "tough month"
    first = kpis[0] if kpis else None
    subject = "%s update, %s: %s" % (m.get("company", "Company"), month, mood)
    if first and main_change is not None:
        subject += ", %s %+.0f%%" % (first["name"], main_change)
    out = ["Subject: " + subject, "", "Hi all,", ""]
    if m.get("tldr"):
        out += [m["tldr"], ""]
    out += ["## Numbers", "", "| metric | %s | vs %s | vs goal |" % (month, p), "| --- | --- | --- | --- |"] + rows
    if month in m.get("cash_month_end", {}):
        out += ["| Cash | %s | | |" % fmt(m["cash_month_end"][month], "money", cur)]
    if burn is not None:
        out += ["| Net burn | %s | | 3-mo avg %s |" % (fmt(burn, "money", cur), fmt(avg, "money", cur))]
    if runway is not None:
        out += ["| Runway | %.1f months | | |" % runway]
    elif avg is not None and avg <= 0:
        out += ["| Runway | cash-flow positive | | |"]
    out.append("")
    for title, key in (("Highlights", "highlights"), ("Lowlights", "lowlights"), ("Asks", "asks")):
        items = m.get(key) or []
        if items:
            out += ["## " + title, ""] + ["- " + x for x in items] + [""]
    out += ["Thanks for the support,", m.get("sender", "")]
    warnings = []
    if not m.get("lowlights"):
        warnings.append("No lowlights: investors trust updates that share bad news too.")
    if runway is not None and runway < 9:
        warnings.append("Runway under 9 months: say so plainly and say what you are doing about it.")
    if not m.get("asks"):
        warnings.append("No asks: every update should ask for something specific (intros, hires, customers).")
    return "\n".join(out).rstrip() + "\n", warnings


def to_plain(md):
    """Markdown tables and headings to a plain-text email body (for mail clients without markdown)."""
    out = []
    for line in md.splitlines():
        if line.startswith("| ---"):
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if cells and cells[0] == "metric":
                continue
            out.append("  %-22s %s" % (cells[0] + ":", "  ".join(c for c in cells[1:] if c)))
        elif line.startswith("## "):
            out.append(line[3:].upper())
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Monthly investor update")
    ap.add_argument("cmd", choices=["write", "check"])
    ap.add_argument("--metrics", default="seed/metrics.json")
    ap.add_argument("--month")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--plain", action="store_true", help="plain-text email body instead of markdown")
    a = ap.parse_args(argv)
    try:
        with open(a.metrics) as fh:
            m = json.load(fh)
        if a.cmd == "check":
            issues = check(m)
            for i in issues:
                print("- " + i)
            print("%d issues" % len(issues))
            return 0
        text, warns = write(m, a.month)
        if a.plain:
            text = to_plain(text)
        print(text)
        for w in warns:
            print("! " + w, file=sys.stderr)
        if a.write:
            os.makedirs("seed/updates", exist_ok=True)
            path = "seed/updates/%s.md" % (a.month or "latest")
            with open(path, "w") as fh:
                fh.write(text)
            print("wrote " + path, file=sys.stderr)
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
