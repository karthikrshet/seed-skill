#!/usr/bin/env python3
"""seed-terms: SAFE, priced-round, exit-waterfall math and a term sheet scanner.

Standard library only. Exact arithmetic (fractions); shares are floored to whole
shares only at the end, so results match a lawyer's spreadsheet to the share.

    python3 terms.py safe  --investment 500k --cap 10m                    # post-money SAFE ownership
    python3 terms.py safe  --investment 500k --cap 10m --type pre --shares 9m
    python3 terms.py round --pre 8m --raise 2m --pool 10 --shares 9m --safe 500k@10m:20
    python3 terms.py waterfall --cap-table cap.json --exit 25m            # who gets what at an exit
    python3 terms.py scan term-sheet.txt [--json]                         # exit 3 when a HIGH flag is found

Amounts: 500k, 1.5m, 2b, $1,500,000, and Indian units 50l / 50 lakh / 2cr / 2 crore.
SAFE spec: [name=]investment[@cap][:discount][/pre], e.g. Northlight=500k@10m:20.
Add --region in for rupee formatting and India-specific notes (CCPS, FEMA pricing).

Not legal, tax or investment advice. A startup lawyer should read every document.
Exit codes: 0 ok, 2 bad input, 3 scan found a HIGH severity clause.
"""

import argparse
import contextlib
import io
import json
import math
import re
import sys
from fractions import Fraction

NOTE = "Arithmetic and keyword reading only. Not legal, tax or investment advice."

# ---------------------------------------------------------------- money helpers
_UNITS = {"k": 10**3, "m": 10**6, "mm": 10**6, "b": 10**9, "bn": 10**9,
          "l": 10**5, "lakh": 10**5, "lakhs": 10**5, "lac": 10**5,
          "cr": 10**7, "crore": 10**7, "crores": 10**7}


def parse_amount(text):
    """'1.5m' -> Fraction(1500000). Raises ValueError on junk."""
    if isinstance(text, (int, float, Fraction)):
        return Fraction(text)
    s = str(text).strip().lower().replace(",", "").replace("$", "").replace("₹", "")
    s = s.replace("rs.", "").replace("rs", "").replace("inr", "").replace("usd", "").strip()
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)\s*([a-z]*)", s)
    if not m or (m.group(2) and m.group(2) not in _UNITS):
        raise ValueError("not an amount: %r" % text)
    return Fraction(m.group(1)) * _UNITS.get(m.group(2), 1)


def parse_pct(text):
    s = str(text).strip().rstrip("%")
    v = Fraction(s)
    if v < 0 or v >= 100:
        raise ValueError("percentage out of range: %r" % text)
    return v / 100


def group_indian(n):
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def money(x, region="us"):
    v = int(round(float(x)))
    sign = "-" if v < 0 else ""
    v = abs(v)
    if region == "in":
        return "%s₹%s" % (sign, group_indian(v))
    return "%s$%s" % (sign, format(v, ","))


def pct(x, places=2):
    return "%.*f%%" % (places, float(x) * 100)


# ---------------------------------------------------------------- SAFEs
def parse_safe(spec):
    """[name=]investment[@cap][:discount][/pre] -> dict."""
    name = None
    if "=" in spec:
        name, spec = spec.split("=", 1)
    kind = "post"
    if spec.endswith("/pre"):
        kind, spec = "pre", spec[:-4]
    disc = Fraction(0)
    if ":" in spec:
        spec, d = spec.split(":", 1)
        disc = parse_pct(d)
    cap = None
    if "@" in spec:
        spec, c = spec.split("@", 1)
        cap = parse_amount(c)
    inv = parse_amount(spec)
    if inv <= 0:
        raise ValueError("SAFE investment must be positive")
    if cap is None and disc == 0:
        raise ValueError("an uncapped, undiscounted SAFE converts at the round price; give a cap or a discount")
    return {"name": name or "SAFE", "investment": inv, "cap": cap, "discount": disc, "type": kind}


def safe_ownership_post(safes):
    """Post-money SAFEs: each owns investment / post-money cap, measured before the priced round."""
    out = []
    for s in safes:
        if s["cap"] is None:
            out.append((s, None))
        else:
            out.append((s, s["investment"] / s["cap"]))
    return out


# ---------------------------------------------------------------- priced round
def priced_round(pre, raise_amt, pool_target, common_shares, pool_unissued=0, safes=(), iterations=200):
    """Solve a priced round with converting SAFEs and the option-pool shuffle.

    common_shares: issued shares + granted options (everything except the unissued pool).
    pool_target:   unissued pool as a share of the post-money fully diluted count.
    Post-money SAFE cap price  = cap / (common + old unissued pool + all SAFE shares)   (YC form:
                                 the pool top-up made for this round is excluded)
    Pre-money SAFE cap price   = cap / (common + old unissued pool)
    Discount price             = round price x (1 - discount)
    Each SAFE converts at the lower price. The coupled system is solved by fixed-point iteration
    on exact fractions; it is a contraction, so it converges in a handful of steps.
    """
    pre, raise_amt = Fraction(pre), Fraction(raise_amt)
    C, U = Fraction(common_shares), Fraction(pool_unissued)
    p = Fraction(pool_target)
    if pre <= 0 or raise_amt <= 0 or C <= 0:
        raise ValueError("pre-money, raise and shares must be positive")
    k = (pre + raise_amt) / pre
    if p * k >= 1:
        raise ValueError("pool target too large for this round")
    safe_shares = [Fraction(0)] * len(safes)
    price = pre / (C + U)
    for _ in range(iterations):
        S = sum(safe_shares)
        E = C + U + S
        T = (p * E * k - U) / (1 - p * k)
        if T < 0:
            T = Fraction(0)
        new_price = pre / (E + T)
        post_cap_base = C + U + S
        pre_cap_base = C + U
        new_safe = []
        for s in safes:
            prices = []
            if s["cap"] is not None:
                base = post_cap_base if s["type"] == "post" else pre_cap_base
                prices.append(s["cap"] / base)
            if s["discount"]:
                prices.append(new_price * (1 - s["discount"]))
            if not prices:
                prices.append(new_price)
            new_safe.append(s["investment"] / min(prices))
        converged = abs(float(new_price - price)) < 1e-12 and all(
            abs(float(a - b)) < 1e-6 for a, b in zip(new_safe, safe_shares))
        # Limit fraction growth: keep exact maths but round tiny tails each pass.
        safe_shares = [x.limit_denominator(10**12) for x in new_safe]
        price = new_price.limit_denominator(10**15)
        if converged:
            break
    S = sum(safe_shares)
    E = C + U + S
    T = max(Fraction(0), (p * E * k - U) / (1 - p * k))
    price = pre / (E + T)
    investor_shares = raise_amt / price
    post_fd = E + T + investor_shares
    rows = [{"holder": "Common + granted options", "shares": math.floor(C)},
            {"holder": "Unissued pool (existing)", "shares": math.floor(U)},
            {"holder": "Pool top-up (pre-money)", "shares": math.floor(T)}]
    for s, n in zip(safes, safe_shares):
        rows.append({"holder": s["name"] + " (SAFE)", "shares": math.floor(n),
                     "conversion_price": float(s["investment"] / n)})
    rows.append({"holder": "New investors", "shares": math.floor(investor_shares)})
    total = sum(r["shares"] for r in rows)
    for r in rows:
        r["pct"] = r["shares"] / total if total else 0
    founders_before = C / (C + U)
    return {
        "price_per_share": float(price),
        "pre_money": float(pre), "raise": float(raise_amt), "post_money": float(pre + raise_amt),
        "pool_topup_shares": math.floor(T),
        "effective_pre_money": float(pre - T * price - S * price),
        "post_fully_diluted": total,
        "rows": rows,
        "common_pct_before": float(founders_before),
        "common_pct_after": float(C / post_fd),
        "investor_pct": float(investor_shares / post_fd),
    }


# ---------------------------------------------------------------- exit waterfall
def waterfall(classes, exit_value):
    """Distribute exit proceeds across share classes.

    classes: [{name, shares, invested, multiple=1, participating=False, cap=None (x invested), seniority=0}]
    Common has invested 0. Higher seniority is paid first; equal seniority is pari passu.
    Each non-participating preferred class converts to common when that pays more; we iterate
    until no class wants to change its decision (stable outcome).
    """
    exit_value = Fraction(exit_value)
    for c in classes:
        c.setdefault("multiple", 1)
        c.setdefault("participating", False)
        c.setdefault("cap", None)
        c.setdefault("seniority", 0)
        c["shares"] = Fraction(c["shares"])
        c["invested"] = Fraction(c.get("invested", 0))
    pref = [c for c in classes if c["invested"] > 0]
    converted = {c["name"]: False for c in pref}

    def run(conv):
        remaining = exit_value
        payout = {c["name"]: Fraction(0) for c in classes}
        for level in sorted({c["seniority"] for c in pref}, reverse=True):
            tier = [c for c in pref if c["seniority"] == level and not conv[c["name"]]]
            owed = {c["name"]: c["invested"] * Fraction(c["multiple"]) for c in tier}
            need = sum(owed.values())
            if need == 0:
                continue
            paid = min(remaining, need)
            for c in tier:
                payout[c["name"]] += paid * owed[c["name"]] / need
            remaining -= paid
        # residual to common, converted preferred, and participating preferred
        part = [c for c in classes if c["invested"] == 0 or conv.get(c["name"]) or c["participating"]]
        for _ in range(len(classes) + 1):
            sh = sum(c["shares"] for c in part)
            if sh == 0 or remaining <= 0:
                break
            capped = None
            for c in part:
                if c["invested"] > 0 and c["participating"] and c["cap"] and not conv[c["name"]]:
                    limit = c["invested"] * Fraction(c["cap"])
                    if payout[c["name"]] + remaining * c["shares"] / sh > limit:
                        capped = c
                        break
            if capped is None:
                for c in part:
                    payout[c["name"]] += remaining * c["shares"] / sh
                remaining = 0
                break
            take = capped["invested"] * Fraction(capped["cap"]) - payout[capped["name"]]
            payout[capped["name"]] += max(take, 0)
            remaining -= max(take, 0)
            part = [c for c in part if c is not capped]
        return payout

    for _ in range(2 * len(pref) + 2):
        changed = False
        for c in pref:
            if c["participating"] and not c["cap"]:
                continue
            trial = dict(converted)
            trial[c["name"]] = not converted[c["name"]]
            if run(trial)[c["name"]] > run(converted)[c["name"]]:
                converted = trial
                changed = True
        if not changed:
            break
    payout = run(converted)
    return [{"class": c["name"], "converted": bool(converted.get(c["name"], False)),
             "payout": float(payout[c["name"]]),
             "per_share": float(payout[c["name"]] / c["shares"]) if c["shares"] else 0.0,
             "pct_of_exit": float(payout[c["name"]] / exit_value) if exit_value else 0.0}
            for c in classes]


# ---------------------------------------------------------------- scanner
RULES = [
    ("liq_pref_multiple", "HIGH", r"\b(1\.[1-9]|[2-9](\.\d+)?)\s*x\b[^.]{0,80}liquidation|liquidation preference[^.]{0,80}\b(1\.[1-9]|[2-9](\.\d+)?)\s*(x|times)",
     "Liquidation preference above 1x: investors take a multiple of their money back before common sees anything.",
     "Can we move to a 1x non-participating preference, which is market standard at seed?"),
    ("participating", "HIGH", r"\bparticipat(ing|ion)\b(?![^.]{0,40}non-?participat)",
     "Participating preferred: investors get their money back AND share in the rest ('double dip').",
     "Can this be non-participating, or at least capped at 2-3x?"),
    ("full_ratchet", "HIGH", r"full[- ]ratchet",
     "Full-ratchet anti-dilution reprices all investor shares to any lower future price.",
     "Can we use broad-based weighted average anti-dilution instead?"),
    ("narrow_wa", "MEDIUM", r"narrow[- ]based",
     "Narrow-based weighted average anti-dilution is harsher on founders than broad-based.",
     "Will you accept broad-based weighted average?"),
    ("redemption", "HIGH", r"\bredemption\b|\bredeem\b",
     "Redemption rights let investors force the company to buy back shares, a cash call that can sink a startup.",
     "Can redemption rights be removed? They are uncommon at seed."),
    ("cumulative_div", "HIGH", r"cumulative dividend|dividends?[^.]{0,40}\baccru",
     "Cumulative dividends accrue every year and add to the preference.",
     "Can dividends be non-cumulative and only when declared by the board?"),
    ("board_control", "HIGH", r"\b(two|2|three|3|a majority)\b[^.]{0,40}(designated|appointed|elected|nominated) by[^.]{0,30}(investor|series|preferred)",
     "Investors may control the board at seed stage.",
     "Can the board be founder-controlled (e.g. 2 founders, 1 investor) until the Series A?"),
    ("protective_ops", "MEDIUM", r"(approval|consent) of[^.]{0,60}(preferred|investor)[^.]{0,120}(budget|hire|hiring|incur|indebtedness|operating plan)",
     "Operational vetoes reach into day-to-day decisions (budgets, hires, debt).",
     "Can the protective provisions be limited to the standard NVCA list?"),
    ("pay_to_play", "MEDIUM", r"pay[- ]to[- ]play",
     "Pay-to-play: investors who skip future rounds lose rights. Usually founder-friendly, check the mechanics.",
     "How exactly are non-participating investors treated?"),
    ("drag_along", "MEDIUM", r"drag[- ]along",
     "Drag-along can force founders to approve a sale.",
     "Who can trigger the drag, is there a minimum price, and are founders' liabilities capped?"),
    ("no_shop", "MEDIUM", r"no[- ]shop[^.]{0,80}\b([4-9]\d|\d{3})\s*days",
     "A no-shop longer than 30 days locks you out of other offers for a long time.",
     "Can the exclusivity period be 30 days or less?"),
    ("exploding", "MEDIUM", r"(expire|void|terminate)s?[^.]{0,60}\b(24|48|72)\s*hours|exploding",
     "An exploding deadline pressures you to sign before you can compare offers.",
     "Can we extend the deadline by a week to review with counsel?"),
    ("vesting_reset", "HIGH", r"(founder|common)[^.]{0,80}(re-?vest|vesting[^.]{0,30}(reset|restart|four|4)[- ]year)",
     "Founder vesting reset: shares you already earned would vest again.",
     "Can we get credit for time served and double-trigger acceleration?"),
    ("super_pro_rata", "MEDIUM", r"super[- ]pro[- ]rata",
     "Super pro rata lets an investor buy more than their share in later rounds, which can crowd out new leads.",
     "Can this be standard pro rata only?"),
    ("mfn", "LOW", r"most favou?red nation|\bMFN\b",
     "MFN: this investor gets any better terms you give later investors in this round.",
     "Does the MFN expire at the next priced round?"),
    ("option_pool_pre", "MEDIUM", r"(option pool|employee pool|ESOP)[^.]{0,120}(pre-?money|prior to the (closing|financing))",
     "The pool increase comes out of the pre-money: founders alone pay for it (the option-pool shuffle).",
     "Can the pool be sized to a 12-18 month hiring plan, or split pre/post?"),
    ("info_rights_heavy", "LOW", r"(weekly|monthly)[^.]{0,40}(financial statements|reports?)[^.]{0,40}(audit|audited)",
     "Heavy reporting obligations cost real time at seed.",
     "Can reporting be quarterly unaudited plus an annual review?"),
    ("personal_guarantee", "HIGH", r"personal(ly)? (guarantee|liab)",
     "Personal guarantees or personal liability for founders are not standard for equity rounds.",
     "Why is a personal guarantee needed? Can it be removed?"),
    # India-specific
    ("fema_pricing", "MEDIUM", r"\b(FEMA|FDI|non-?resident|foreign investor)\b",
     "India: shares issued to non-residents must be priced at or above fair value (valuation report) under FEMA, and filed (FC-GPR).",
     "Is a registered valuer / merchant banker report in place, and who files FC-GPR?"),
    ("ccps_fixed_ratio", "LOW", r"\bCCPS\b|compulsorily convertible",
     "India: CCPS conversion ratio and floor/cap must be fixed upfront to meet pricing rules.",
     "Is the conversion formula fixed at issue, with the floor price documented?"),
]


def scan(text):
    clauses = [c.strip() for c in re.split(r"(?<=[.;])\s+|\n{2,}", text) if c.strip()]
    hits = []
    for key, sev, pattern, why, ask in RULES:
        rx = re.compile(pattern, re.I)
        for c in clauses:
            if rx.search(c):
                if key == "participating" and re.search(r"non-?participat", c, re.I):
                    continue
                hits.append({"rule": key, "severity": sev, "excerpt": c[:240], "why": why, "ask": ask})
                break
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    hits.sort(key=lambda h: order[h["severity"]])
    return hits


# ---------------------------------------------------------------- CLI
def cmd_safe(a):
    region = a.region
    if a.type == "post":
        own = Fraction(a.investment) / a.cap
        print("Post-money SAFE: %s at a %s post-money cap" % (money(a.investment, region), money(a.cap, region)))
        print("  owns %s of the company before the priced round" % pct(own))
        others = sum((s["investment"] / s["cap"] for s in a.other if s["cap"]), Fraction(0))
        if a.other:
            total = own + others
            print("  all SAFEs together own %s; founders and pool keep %s" % (pct(total), pct(1 - total)))
        out = {"type": "post", "ownership": float(own)}
    else:
        if not a.shares:
            raise SystemExit("pre-money SAFE needs --shares (fully diluted shares before the SAFE)")
        price = Fraction(a.cap) / a.shares
        n = Fraction(a.investment) / price
        own = n / (a.shares + n)
        print("Pre-money SAFE: %s at a %s pre-money cap" % (money(a.investment, region), money(a.cap, region)))
        print("  converts at %.4f a share into %s shares, %s before new money" % (float(price), format(math.floor(n), ","), pct(own)))
        print("  note: later SAFEs dilute this one too, unlike the post-money form")
        out = {"type": "pre", "ownership": float(own), "price": float(price)}
    if region == "in":
        print("  India: most Indian SAFEs are issued as CCPS or iSAFE notes; FEMA pricing applies to non-residents.")
    print(NOTE)
    return out


def cmd_round(a):
    res = priced_round(a.pre, a.raise_, a.pool, a.shares, a.unissued, a.safe)
    r = a.region
    print("Priced round: %s pre-money, %s raised, %s post" % (money(res["pre_money"], r), money(res["raise"], r), money(res["post_money"], r)))
    print("  price per share     %.6f" % res["price_per_share"])
    print("  pool top-up         %s shares (paid for by existing holders)" % format(res["pool_topup_shares"], ","))
    print("  effective pre-money %s (headline pre minus the pool top-up and SAFE conversions)" % money(res["effective_pre_money"], r))
    print()
    print("  %-32s %14s %9s" % ("holder", "shares", "post %"))
    for row in res["rows"]:
        if row["shares"] == 0 and row["holder"] != "Common + granted options":
            continue
        print("  %-32s %14s %9s" % (row["holder"], format(row["shares"], ","), pct(row["pct"])))
    print("  %-32s %14s" % ("total", format(res["post_fully_diluted"], ",")))
    print()
    print("  common + granted options: %s before -> %s after" % (pct(res["common_pct_before"]), pct(res["common_pct_after"])))
    print(NOTE)
    return res


def cmd_waterfall(a):
    with open(a.cap_table) as fh:
        data = json.load(fh)
    classes = data["classes"] if isinstance(data, dict) else data
    exits = [parse_amount(x) for x in a.exit]
    results = {}
    for ev in exits:
        rows = waterfall([dict(c) for c in classes], ev)
        results[str(float(ev))] = rows
        print("Exit at %s" % money(ev, a.region))
        for row in rows:
            flag = " (converts)" if row["converted"] else ""
            print("  %-22s %16s %8s%s" % (row["class"], money(row["payout"], a.region), pct(row["pct_of_exit"], 1), flag))
    print(NOTE)
    return results


def cmd_scan(a):
    with open(a.file, encoding="utf-8", errors="replace") as fh:
        hits = scan(fh.read())
    if a.json:
        print(json.dumps({"flags": hits, "note": NOTE}, indent=2))
    else:
        if not hits:
            print("No known traps found. The scanner only knows the rules it has; a lawyer still reads it.")
        for h in hits:
            print("[%s] %s" % (h["severity"], h["rule"]))
            print("  why: %s" % h["why"])
            print("  ask: %s" % h["ask"])
            print("  text: %s" % h["excerpt"])
        print(NOTE)
    return 3 if any(h["severity"] == "HIGH" for h in hits) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="SAFE, priced round, waterfall and term sheet scanner")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--region", choices=["us", "in"], default="us")

    s = sub.add_parser("safe")
    s.add_argument("--investment", type=parse_amount, required=True)
    s.add_argument("--cap", type=parse_amount, required=True)
    s.add_argument("--type", choices=["post", "pre"], default="post")
    s.add_argument("--shares", type=parse_amount)
    s.add_argument("--other", type=parse_safe, action="append", default=[])
    s.add_argument("--json", action="store_true")
    common(s)

    r = sub.add_parser("round")
    r.add_argument("--pre", type=parse_amount, required=True)
    r.add_argument("--raise", dest="raise_", type=parse_amount, required=True)
    r.add_argument("--pool", type=parse_pct, default=Fraction(0))
    r.add_argument("--shares", type=parse_amount, required=True, help="issued shares + granted options")
    r.add_argument("--unissued", type=parse_amount, default=Fraction(0), help="unissued pool before the round")
    r.add_argument("--safe", type=parse_safe, action="append", default=[])
    r.add_argument("--json", action="store_true")
    common(r)

    w = sub.add_parser("waterfall")
    w.add_argument("--cap-table", required=True)
    w.add_argument("--exit", action="append", required=True)
    w.add_argument("--json", action="store_true")
    common(w)

    sc = sub.add_parser("scan")
    sc.add_argument("file")
    sc.add_argument("--json", action="store_true")

    try:
        a = ap.parse_args(argv)
        if a.cmd == "safe":
            if a.json:
                with contextlib.redirect_stdout(io.StringIO()):
                    out = cmd_safe(a)
                print(json.dumps(out, indent=2))
            else:
                cmd_safe(a)
        elif a.cmd == "round":
            res = priced_round(a.pre, a.raise_, a.pool, a.shares, a.unissued, a.safe) if a.json else cmd_round(a)
            if a.json:
                print(json.dumps(res, indent=2))
        elif a.cmd == "waterfall":
            if a.json:
                with contextlib.redirect_stdout(io.StringIO()):
                    out = cmd_waterfall(a)
                print(json.dumps(out, indent=2))
            else:
                cmd_waterfall(a)
        elif a.cmd == "scan":
            return cmd_scan(a)
    except (ValueError, KeyError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
