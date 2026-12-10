#!/usr/bin/env python3
"""seed-model: a 36-month operating model with scenarios and sensitivity.

Standard library only, deterministic. Supports SaaS (subscription) and marketplace
(orders x price x take rate) businesses, a hiring plan, staged fundraising and
bear / base / bull scenarios.

    python3 model.py init                       # write seed/assumptions.json from the example
    python3 model.py run [--scenario bull]      # summary table
    python3 model.py run --months               # month by month
    python3 model.py run --write                # save seed/model.json and seed/model.csv
    python3 model.py scenarios                  # bear / base / bull side by side
    python3 model.py sensitivity                # tornado: what moves runway the most
    python3 model.py funds                      # does use of funds add up to the raise?

Summary terms
  breakeven_month   first month with net >= 0 that every later month keeps (None if never)
  runway_months     months until cash first goes below zero (36 if it never does)
  default_alive     reaches break-even before the cash runs out, on current assumptions
  ltv               monthly gross profit per customer / monthly churn, capped at 60 months
  cac_payback       CAC / monthly gross profit per customer, in months
  burn_multiple     net burn / net new ARR over the first 12 months (SaaS); lower is better

Projections from your own assumptions: a plan, not a forecast. Not investment advice.
Exit codes: 0 ok, 1 funds do not add up / file exists, 2 bad input.
"""

import argparse
import copy
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "assumptions.example.json")
MONTHS = 36
LTV_CAP_MONTHS = 60
NOTE = "Projections from your own assumptions: a plan, not a forecast. Not investment advice."

SCENARIOS = {
    "bear": {"growth": 0.6, "churn": 1.4, "cac": 1.3, "price": 0.9},
    "base": {"growth": 1.0, "churn": 1.0, "cac": 1.0, "price": 1.0},
    "bull": {"growth": 1.3, "churn": 0.8, "cac": 0.85, "price": 1.05},
}

REQUIRED = ["business_model", "start_month", "starting_cash", "new_customers_month_1",
            "new_customer_growth_pct", "churn_monthly_pct", "cac", "monthly_opex", "team"]


class InputError(ValueError):
    pass


def validate(a):
    missing = [k for k in REQUIRED if k not in a]
    if missing:
        raise InputError("missing inputs: " + ", ".join(missing))
    if a["business_model"] not in ("saas", "marketplace"):
        raise InputError("business_model must be 'saas' or 'marketplace'")
    if a["business_model"] == "saas":
        for k in ("arpa_monthly", "gross_margin_pct"):
            if k not in a:
                raise InputError("saas needs " + k)
    else:
        for k in ("orders_per_customer_month", "price_per_order", "take_rate_pct", "cost_per_order"):
            if k not in a:
                raise InputError("marketplace needs " + k)
    g = a["new_customer_growth_pct"]
    if not isinstance(g, list) or len(g) != 3:
        raise InputError("new_customer_growth_pct must be a list of 3 yearly monthly-growth rates")
    if not 0 <= a["churn_monthly_pct"] < 100:
        raise InputError("churn_monthly_pct must be between 0 and 100")
    try:
        y, m = map(int, a["start_month"].split("-"))
        assert 1 <= m <= 12
    except Exception:
        raise InputError("start_month must be YYYY-MM") from None
    for key in ("starting_cash", "cac", "monthly_opex"):
        if a[key] < 0:
            raise InputError(key + " cannot be negative")


def month_label(start, i):
    y, m = map(int, start.split("-"))
    m0 = m - 1 + i
    return "%04d-%02d" % (y + m0 // 12, m0 % 12 + 1)


def unit_gross_profit(a, price_mult=1.0):
    """Monthly revenue and gross profit per active customer."""
    if a["business_model"] == "saas":
        rev = a["arpa_monthly"] * price_mult
        return rev, rev * a["gross_margin_pct"] / 100.0
    orders = a["orders_per_customer_month"]
    gmv = orders * a["price_per_order"] * price_mult
    rev = gmv * a["take_rate_pct"] / 100.0
    return rev, rev - orders * a["cost_per_order"]


def run(a, scenario="base", overrides=None):
    validate(a)
    a = copy.deepcopy(a)
    for k, v in (overrides or {}).items():
        a[k] = v
    s = SCENARIOS[scenario]
    churn = min(0.99, a["churn_monthly_pct"] / 100.0 * s["churn"])
    cac = a["cac"] * s["cac"]
    cac_inflation = a.get("cac_inflation_pct_per_year", 0) / 100.0
    rev_pc, gp_pc = unit_gross_profit(a, s["price"])
    overhead = 1 + a.get("payroll_overhead_pct", 0) / 100.0
    raises = {r["month"]: r["amount"] for r in a.get("fundraising", [])}
    one_offs = {}
    for o in a.get("one_off_costs", []):
        one_offs[o["month"]] = one_offs.get(o["month"], 0) + o["amount"]

    cash = float(a["starting_cash"])
    customers = float(a.get("starting_customers", 0))
    new = float(a["new_customers_month_1"])
    rows = []
    for i in range(MONTHS):
        year = i // 12
        if i > 0:
            new *= 1 + a["new_customer_growth_pct"][year] / 100.0 * s["growth"]
        churned = customers * churn
        customers = customers - churned + new
        revenue = customers * rev_pc
        gross = customers * gp_pc
        payroll = sum(t["monthly_salary"] * t.get("count", 1) for t in a["team"]
                      if t.get("start_month", 1) <= i + 1 <= t.get("end_month", MONTHS))
        payroll *= overhead
        marketing = new * cac * (1 + cac_inflation) ** year
        other = a["monthly_opex"] * (1 + a.get("opex_growth_pct_per_year", 0) / 100.0) ** year
        other += one_offs.get(i + 1, 0)
        opex = payroll + marketing + other
        net = gross - opex
        cash += net + raises.get(i + 1, 0)
        rows.append({"month": i + 1, "date": month_label(a["start_month"], i),
                     "new_customers": round(new, 2), "churned": round(churned, 2),
                     "customers": round(customers, 2), "revenue": round(revenue, 2),
                     "gross_profit": round(gross, 2), "payroll": round(payroll, 2),
                     "marketing": round(marketing, 2), "other_opex": round(other, 2),
                     "opex": round(opex, 2), "net": round(net, 2), "cash": round(cash, 2),
                     "raise": raises.get(i + 1, 0)})
    return rows, summarize(a, rows, rev_pc, gp_pc, churn, cac)


def summarize(a, rows, rev_pc, gp_pc, churn, cac):
    nets = [r["net"] for r in rows]
    breakeven = None
    for i in range(len(nets)):
        if all(n >= 0 for n in nets[i:]):
            breakeven = i + 1
            break
    cash_out = next((r["month"] for r in rows if r["cash"] < 0), None)
    runway = (cash_out - 1) if cash_out else MONTHS
    life = min(LTV_CAP_MONTHS, (1 / churn) if churn > 0 else LTV_CAP_MONTHS)
    ltv = gp_pc * life
    payback = (cac / gp_pc) if gp_pc > 0 else None
    rev = [sum(r["revenue"] for r in rows[y * 12:(y + 1) * 12]) for y in range(3)]
    burn_y1 = -sum(min(0, r["net"]) for r in rows[:12])
    net_new_arr = rows[11]["revenue"] * 12
    out = {
        "revenue_y1": round(rev[0], 2), "revenue_y2": round(rev[1], 2), "revenue_y3": round(rev[2], 2),
        "exit_run_rate_arr": round(rows[-1]["revenue"] * 12, 2),
        "customers_m36": round(rows[-1]["customers"]),
        "peak_burn": round(-min(0, min(nets)), 2),
        "peak_burn_month": nets.index(min(nets)) + 1,
        "breakeven_month": breakeven,
        "cash_out_month": cash_out,
        "runway_months": runway,
        "lowest_cash": round(min(r["cash"] for r in rows), 2),
        "ending_cash": round(rows[-1]["cash"], 2),
        "default_alive": breakeven is not None and (cash_out is None or breakeven < cash_out),
        "unit": {
            "revenue_per_customer_month": round(rev_pc, 2),
            "gross_profit_per_customer_month": round(gp_pc, 2),
            "ltv": round(ltv, 2), "cac": round(cac, 2),
            "ltv_to_cac": round(ltv / cac, 2) if cac else None,
            "cac_payback_months": round(payback, 1) if payback else None,
        },
        "burn_multiple_y1": round(burn_y1 / net_new_arr, 2) if net_new_arr > 0 else None,
        "warnings": [],
    }
    w = out["warnings"]
    if gp_pc <= 0:
        w.append("Each customer loses money every month: negative contribution margin.")
    if out["unit"]["ltv_to_cac"] is not None and out["unit"]["ltv_to_cac"] < 3:
        w.append("LTV:CAC below 3x: investors will question the growth engine.")
    if payback and payback > 18:
        w.append("CAC payback above 18 months ties up a lot of cash per customer.")
    if runway < 18:
        w.append("Less than 18 months of runway: plan the next raise now.")
    if churn * 100 > 8 and a["business_model"] == "saas":
        w.append("SaaS churn above 8%/month means most customers leave within a year.")
    if out["burn_multiple_y1"] and out["burn_multiple_y1"] > 3:
        w.append("Year-1 burn multiple above 3x: you burn a lot per dollar of new ARR.")
    return out


def sensitivity(a, swing=0.2):
    """Shift each driver by +/- swing, report the effect on runway and month-36 ARR."""
    _, base = run(a)
    drivers = ["new_customers_month_1", "churn_monthly_pct", "cac", "monthly_opex"]
    drivers.append("arpa_monthly" if a["business_model"] == "saas" else "take_rate_pct")
    out = []
    for d in drivers:
        res = {}
        for sign in (-1, 1):
            _, s = run(a, overrides={d: a[d] * (1 + sign * swing)})
            res[sign] = s
        out.append({"driver": d,
                    "runway_low": res[-1]["runway_months"], "runway_high": res[1]["runway_months"],
                    "cash_low": res[-1]["ending_cash"], "cash_high": res[1]["ending_cash"],
                    "arr_low": res[-1]["exit_run_rate_arr"], "arr_high": res[1]["exit_run_rate_arr"],
                    "arr_spread": abs(res[1]["exit_run_rate_arr"] - res[-1]["exit_run_rate_arr"])})
    out.sort(key=lambda r: -r["arr_spread"])
    return base, out


def check_funds(a):
    total = sum(f["amount"] for f in a.get("fundraising", []))
    uses = a.get("use_of_funds", {})
    used = sum(uses.values())
    pct = {k: (v / used * 100 if used else 0) for k, v in uses.items()}
    return total, used, pct


def group_indian(n):
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail, parts = s[:-3], s[-3:], []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + parts + [tail])


def fmt(x, cur):
    v = int(round(abs(x)))
    sign = "-" if x < 0 else ""
    if cur == "INR":
        return sign + "₹" + group_indian(v)  # 1,23,45,678: lakh and crore grouping
    return sign + "$" + format(v, ",")


def load(path):
    try:
        with open(path) as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise InputError("no assumptions at %s: run `model.py init` first" % path) from None


def print_summary(s, cur, label="base"):
    u = s["unit"]
    print("Scenario: %s" % label)
    print("  revenue          y1 %s   y2 %s   y3 %s" % (fmt(s["revenue_y1"], cur), fmt(s["revenue_y2"], cur), fmt(s["revenue_y3"], cur)))
    print("  exit ARR (m36)   %s   customers %s" % (fmt(s["exit_run_rate_arr"], cur), format(s["customers_m36"], ",")))
    print("  peak burn        %s in month %d" % (fmt(s["peak_burn"], cur), s["peak_burn_month"]))
    print("  break-even       %s" % ("month %d" % s["breakeven_month"] if s["breakeven_month"] else "not within 36 months"))
    print("  runway           %s" % ("never runs out (low point %s)" % fmt(s["lowest_cash"], cur) if s["cash_out_month"] is None
                                     else "%d months (cash out in month %d)" % (s["runway_months"], s["cash_out_month"])))
    print("  default alive    %s" % ("yes" if s["default_alive"] else "NO"))
    print("  unit economics   LTV %s, CAC %s, LTV:CAC %sx, payback %s months" % (
        fmt(u["ltv"], cur), fmt(u["cac"], cur), u["ltv_to_cac"], u["cac_payback_months"]))
    for w in s["warnings"]:
        print("  ! " + w)


def main(argv=None):
    ap = argparse.ArgumentParser(description="36-month startup model")
    ap.add_argument("cmd", choices=["init", "run", "scenarios", "sensitivity", "funds"])
    ap.add_argument("--assumptions", default="seed/assumptions.json")
    ap.add_argument("--scenario", choices=list(SCENARIOS), default="base")
    ap.add_argument("--months", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "init":
            if os.path.exists(a.assumptions) and not a.force:
                print("%s already exists (use --force to overwrite)" % a.assumptions, file=sys.stderr)
                return 1
            os.makedirs(os.path.dirname(a.assumptions) or ".", exist_ok=True)
            with open(EXAMPLE) as src, open(a.assumptions, "w") as dst:
                dst.write(src.read())
            print("wrote %s: edit it, then run `model.py run`" % a.assumptions)
            return 0
        data = load(a.assumptions)
        cur = data.get("currency", "USD")
        if a.cmd == "run":
            rows, s = run(data, a.scenario)
            if a.json:
                print(json.dumps({"summary": s, "months": rows if a.months else None}, indent=2))
            else:
                if a.months:
                    print("%-8s %10s %12s %12s %12s" % ("month", "customers", "revenue", "net", "cash"))
                    for r in rows:
                        print("%-8s %10s %12s %12s %12s" % (r["date"], format(int(r["customers"]), ","),
                              fmt(r["revenue"], cur), fmt(r["net"], cur), fmt(r["cash"], cur)))
                print_summary(s, cur, a.scenario)
                print(NOTE)
            if a.write:
                out_dir = os.path.dirname(a.assumptions) or "."
                with open(os.path.join(out_dir, "model.json"), "w") as fh:
                    json.dump({"scenario": a.scenario, "summary": s, "months": rows, "currency": cur}, fh, indent=2)
                with open(os.path.join(out_dir, "model.csv"), "w", newline="") as fh:
                    wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
                    wr.writeheader()
                    wr.writerows(rows)
                print("wrote %s/model.json and model.csv" % out_dir)
        elif a.cmd == "scenarios":
            res = {k: run(data, k)[1] for k in SCENARIOS}
            if a.json:
                print(json.dumps(res, indent=2))
                return 0
            keys = [("revenue_y3", "revenue y3"), ("exit_run_rate_arr", "exit ARR"),
                    ("lowest_cash", "lowest cash"), ("breakeven_month", "break-even month"),
                    ("runway_months", "runway months")]
            print("%-18s %16s %16s %16s" % ("", "bear", "base", "bull"))
            for k, label in keys:
                vals = []
                for sc in SCENARIOS:
                    v = res[sc][k]
                    vals.append("-" if v is None else (fmt(v, cur) if "month" not in k else str(v)))
                print("%-18s %16s %16s %16s" % (label, *vals))
            print("%-18s %16s %16s %16s" % ("default alive", *["yes" if res[s]["default_alive"] else "NO" for s in SCENARIOS]))
            print(NOTE)
        elif a.cmd == "sensitivity":
            base, rows = sensitivity(data)
            print("Each driver moved -20% / +20%, ranked by effect on month-36 ARR")
            print("%-24s %15s %27s %27s" % ("driver", "runway", "cash at month 36", "exit ARR"))
            for r in rows:
                print("%-24s %6s -> %-6s %12s -> %-12s %12s -> %-12s" % (
                      r["driver"], r["runway_low"], r["runway_high"], fmt(r["cash_low"], cur), fmt(r["cash_high"], cur),
                      fmt(r["arr_low"], cur), fmt(r["arr_high"], cur)))
            print(NOTE)
        elif a.cmd == "funds":
            total, used, pct = check_funds(data)
            for k, v in pct.items():
                print("  %-20s %5.1f%%  %s" % (k, v, fmt(data["use_of_funds"][k], cur)))
            print("  raise %s, use of funds %s" % (fmt(total, cur), fmt(used, cur)))
            if abs(total - used) > 0.5:
                print("  use of funds does not add up to the raise (off by %s)" % fmt(used - total, cur))
                return 1
            print("  adds up.")
    except InputError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
