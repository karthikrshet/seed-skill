#!/usr/bin/env python3
"""seed-market: TAM / SAM / SOM, top-down and bottom-up, with low-high ranges,
a source on every input and a triangulation check.

    python3 market.py init                 # write seed/market.json from the example
    python3 market.py size [--json]        # the sizing, both methods, with ranges
    python3 market.py size --write         # also save seed/market.md and seed/market-result.json

Input (seed/market.json)
  top_down:  {"base": {value, low?, high?, source, what}, "filters": [{name, pct, low?, high?, source}]}
             TAM = base; each filter narrows TAM -> SAM. "sam_after" says how many filters make the SAM.
  bottom_up: {"segments": [{name, units, price_per_year, low_units?, high_units?, source}]}
             SAM_bu = sum(units x price_per_year)
  som:       {"share_pct": n, "years": n, "source": "..."}  SOM = SAM x share (capped by sanity checks)

Checks
  - every input has a source (a URL or a named report); unsourced inputs are flagged
  - top-down SAM and bottom-up SAM within 2x of each other, else flagged
  - SOM share above 10% of SAM in 3-5 years is flagged as aggressive
  - percentages outside 0-100 are refused

Exit codes: 0 ok, 1 file exists, 2 bad input.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "market.example.json")


class InputError(ValueError):
    pass


def _rng(item, key="value"):
    v = float(item[key])
    lo = float(item.get("low", item.get("low_" + key, v)))
    hi = float(item.get("high", item.get("high_" + key, v)))
    if not lo <= v <= hi:
        raise InputError("%s: low <= value <= high is required" % item.get("name", item.get("what", key)))
    return lo, v, hi


def size(m):
    flags = []
    td = m.get("top_down")
    bu = m.get("bottom_up")
    if not td and not bu:
        raise InputError("need top_down and/or bottom_up")
    out = {"currency": m.get("currency", "USD")}

    def need_source(item, label):
        src = (item.get("source") or "").strip()
        if not src:
            flags.append("No source for %s." % label)
        elif src.upper().startswith(("REPLACE", "TODO", "TBD")):
            flags.append("Placeholder source for %s: replace it with a real report or URL." % label)

    if td:
        lo, v, hi = _rng(td["base"])
        need_source(td["base"], "the top-down base")
        tam = [lo, v, hi]
        sam = list(tam)
        cut = td.get("sam_after", len(td.get("filters", [])))
        steps = [{"step": td["base"].get("what", "base"), "value": tam[1]}]
        for i, f in enumerate(td.get("filters", [])):
            p = float(f["pct"])
            plo, phi = float(f.get("low", p)), float(f.get("high", p))
            for x in (p, plo, phi):
                if not 0 < x <= 100:
                    raise InputError("filter %s: pct must be in (0, 100]" % f.get("name"))
            need_source(f, "filter '%s'" % f.get("name"))
            if i < cut:
                sam = [sam[0] * plo / 100, sam[1] * p / 100, sam[2] * phi / 100]
            steps.append({"step": f.get("name"), "pct": p, "value": sam[1]})
        out["top_down"] = {"tam": tam, "sam": sam, "steps": steps}

    if bu:
        total = [0.0, 0.0, 0.0]
        segs = []
        for s in bu["segments"]:
            u = float(s["units"])
            ulo, uhi = float(s.get("low_units", u)), float(s.get("high_units", u))
            price = float(s["price_per_year"])
            plo, phi = float(s.get("low_price", price)), float(s.get("high_price", price))
            need_source(s, "segment '%s'" % s.get("name"))
            seg = [ulo * plo, u * price, uhi * phi]
            total = [a + b for a, b in zip(total, seg)]
            segs.append({"name": s["name"], "value": seg[1], "units": u, "price_per_year": price})
        out["bottom_up"] = {"sam": total, "segments": segs}

    sams = [x["sam"][1] for x in (out.get("top_down"), out.get("bottom_up")) if x]
    if len(sams) == 2:
        ratio = max(sams) / min(sams) if min(sams) > 0 else float("inf")
        out["triangulation_ratio"] = round(ratio, 2)
        if ratio > 2:
            flags.append("Top-down and bottom-up SAM differ by %.1fx: one of them has a wrong assumption." % ratio)
        # Investors trust bottom-up more: use it as the headline SAM when present.
        headline = out["bottom_up"]["sam"]
    else:
        headline = (out.get("bottom_up") or out.get("top_down"))["sam"]
    out["sam"] = headline
    out["tam"] = out["top_down"]["tam"] if td else headline

    som = m.get("som")
    if som:
        share = float(som["share_pct"])
        if not 0 < share <= 100:
            raise InputError("som.share_pct must be in (0, 100]")
        years = som.get("years", 5)
        out["som"] = [x * share / 100 for x in headline]
        out["som_years"] = years
        if share > 10:
            flags.append("A %.0f%% share of SAM in %s years is aggressive; seed investors expect low single digits." % (share, years))
        need_source(som, "the SOM share")
    if out["sam"][1] > out["tam"][1] * 1.0001:
        flags.append("SAM is larger than TAM: check the units (yearly vs monthly, users vs households).")
    out["flags"] = flags
    return out


def fmt(x, cur="USD"):
    sym = "₹" if cur == "INR" else "$"
    x = float(x)
    if cur == "INR":
        if x >= 1e7:
            return "%s%.1f Cr" % (sym, x / 1e7)
        if x >= 1e5:
            return "%s%.1f L" % (sym, x / 1e5)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= div:
            return "%s%.1f%s" % (sym, x / div, suf)
    return "%s%.0f" % (sym, x)


def rng(t, cur):
    lo, v, hi = t
    if lo == v == hi:
        return fmt(v, cur)
    return "%s (%s to %s)" % (fmt(v, cur), fmt(lo, cur), fmt(hi, cur))


def to_markdown(m, r):
    cur = r["currency"]
    lines = ["# Market size: %s" % m.get("company", "your company"), ""]
    lines += ["| | value |", "| --- | --- |",
              "| TAM | %s |" % rng(r["tam"], cur), "| SAM | %s |" % rng(r["sam"], cur)]
    if "som" in r:
        lines.append("| SOM (%s yrs) | %s |" % (r["som_years"], rng(r["som"], cur)))
    lines.append("")
    if "top_down" in r:
        lines += ["## Top-down", ""]
        for s in r["top_down"]["steps"]:
            lines.append("- %s%s: %s" % (s["step"], " (%s%%)" % s["pct"] if "pct" in s else "", fmt(s["value"], cur)))
        lines.append("")
    if "bottom_up" in r:
        lines += ["## Bottom-up", ""]
        for s in r["bottom_up"]["segments"]:
            lines.append("- %s: %s units x %s a year = %s" % (s["name"], format(int(s["units"]), ","), fmt(s["price_per_year"], cur), fmt(s["value"], cur)))
        lines.append("")
    if "triangulation_ratio" in r:
        lines += ["Top-down vs bottom-up SAM ratio: %.2fx" % r["triangulation_ratio"], ""]
    if r["flags"]:
        lines += ["## Flags", ""] + ["- " + f for f in r["flags"]] + [""]
    lines += ["## Sources", ""]
    srcs = []
    td, bu = m.get("top_down", {}), m.get("bottom_up", {})
    for item in [td.get("base", {})] + td.get("filters", []) + bu.get("segments", []) + [m.get("som", {})]:
        if item.get("source") and item["source"] not in srcs:
            srcs.append(item["source"])
    lines += ["- " + s for s in srcs]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="TAM / SAM / SOM sizing")
    ap.add_argument("cmd", choices=["init", "size"])
    ap.add_argument("--file", default="seed/market.json")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "init":
            if os.path.exists(a.file) and not a.force:
                print("%s already exists" % a.file, file=sys.stderr)
                return 1
            os.makedirs(os.path.dirname(a.file) or ".", exist_ok=True)
            with open(EXAMPLE) as s, open(a.file, "w") as d:
                d.write(s.read())
            print("wrote %s" % a.file)
            return 0
        with open(a.file) as fh:
            m = json.load(fh)
        r = size(m)
        if a.json:
            print(json.dumps(r, indent=2))
        else:
            print(to_markdown(m, r))
        if a.write:
            d = os.path.dirname(a.file) or "."
            with open(os.path.join(d, "market.md"), "w") as fh:
                fh.write(to_markdown(m, r))
            with open(os.path.join(d, "market-result.json"), "w") as fh:
                json.dump(r, fh, indent=2)
    except (InputError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
