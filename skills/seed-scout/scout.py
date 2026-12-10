#!/usr/bin/env python3
"""seed-scout: find competitors' weak points in their own App Store reviews.

Uses Apple's free public endpoints (no key): the iTunes Search / Lookup API and the
customer-reviews RSS feed (up to 10 pages x 50 = 500 most recent reviews per app).

    python3 scout.py search "dog walking" [--country in]      # find app ids
    python3 scout.py analyze 123456789 987654321 [--country us] [--pages 10] [--json] [--write]
    python3 scout.py analyze --from-file reviews.json         # offline: a saved list of reviews

Method
  - A review is negative at 1-2 stars, neutral at 3, positive at 4-5.
  - Each negative review is tagged with every complaint theme whose phrases it mentions
    (word-boundary matching on a curated lexicon, so "fee" does not match "feedback").
  - For each theme: count, share of negative reviews, and a 95% Wilson score interval,
    which stays honest on small samples (a 3-of-5 theme is not "60%" with certainty).
  - Trend: theme share in the newer half of the sample vs the older half.
  - Up to three short example quotes per theme, newest first.
  - Themes are ranked by the lower bound of the interval, not the raw share, so a
    theme seen in 2 reviews cannot outrank one seen in 80.

Exit codes: 0 ok, 2 bad input, 4 network error.
"""

import argparse
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request

UA = "seed-skill/1.0 (+https://github.com/karthikrshet/seed-skill)"

THEMES = {
    "pricing & fees": ["price", "prices", "pricing", "expensive", "overpriced", "fee", "fees", "surcharge",
                       "hidden charge", "hidden charges", "service charge", "costly", "too much money", "rip off", "ripoff"],
    "cancellations & no-shows": ["cancel", "cancelled", "canceled", "cancellation", "no show", "no-show",
                                 "didn't show", "never showed", "never came", "last minute", "stood up"],
    "bugs & crashes": ["crash", "crashes", "crashing", "bug", "bugs", "buggy", "glitch", "glitchy", "freezes",
                       "frozen", "not working", "doesn't work", "broken", "error"],
    "customer support": ["support", "customer service", "no response", "no reply", "chatbot", "bot",
                         "can't reach", "cannot reach", "unhelpful", "rude", "helpline"],
    "refunds & billing": ["refund", "refunds", "charged twice", "double charged", "billing", "overcharged",
                          "money back", "auto-renew", "auto renew", "deducted"],
    "subscription & paywall": ["subscription", "subscribe", "paywall", "premium", "trial", "membership"],
    "login & account": ["login", "log in", "sign in", "otp", "password", "account locked", "verification", "banned", "blocked"],
    "speed & performance": ["slow", "lag", "laggy", "loading", "takes forever", "battery", "drains"],
    "late delivery & reliability": ["late", "delay", "delayed", "wait", "waited", "waiting", "unreliable", "never arrived"],
    "quality": ["quality", "cold", "stale", "dirty", "unprofessional", "poor service", "worst service", "inexperienced"],
    "ads & spam": ["ads", "advert", "advertisement", "spam", "notifications", "pop up", "popup"],
    "safety & trust": ["scam", "fraud", "unsafe", "safety", "stolen", "theft", "fake", "trust"],
    "privacy & data": ["privacy", "data", "permissions", "tracking", "location access"],
    "ux & navigation": ["confusing", "hard to use", "complicated", "navigate", "navigation", "update ruined", "new update", "ui"],
}

_COMPILED = {t: [re.compile(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])") for p in ph] for t, ph in THEMES.items()}


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def themes_of(text):
    t = text.lower().replace("’", "'")
    return [name for name, rxs in _COMPILED.items() if any(r.search(t) for r in rxs)]


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def search(term, country="us", limit=10):
    q = urllib.parse.urlencode({"term": term, "entity": "software", "country": country, "limit": limit})
    data = http_json("https://itunes.apple.com/search?" + q)
    return [{"id": a["trackId"], "name": a["trackName"], "seller": a.get("sellerName"),
             "rating": a.get("averageUserRating"), "ratings": a.get("userRatingCount"),
             "price": a.get("formattedPrice")} for a in data.get("results", [])]


def lookup(app_id, country="us"):
    data = http_json("https://itunes.apple.com/lookup?id=%s&country=%s" % (app_id, country))
    res = data.get("results") or [{}]
    a = res[0]
    return {"id": app_id, "name": a.get("trackName", str(app_id)), "rating": a.get("averageUserRating"),
            "ratings": a.get("userRatingCount"), "seller": a.get("sellerName")}


def parse_rss(data):
    out = []
    for e in (data.get("feed", {}).get("entry") or []):
        if "im:rating" not in e:
            continue  # the first entry of some pages is the app itself
        out.append({"rating": int(e["im:rating"]["label"]),
                    "title": e.get("title", {}).get("label", ""),
                    "text": e.get("content", {}).get("label", ""),
                    "date": e.get("updated", {}).get("label", ""),
                    "version": e.get("im:version", {}).get("label", "")})
    return out


def fetch_reviews(app_id, country="us", pages=10):
    reviews = []
    for page in range(1, pages + 1):
        url = "https://itunes.apple.com/%s/rss/customerreviews/page=%d/id=%s/sortby=mostrecent/json" % (country, page, app_id)
        batch = parse_rss(http_json(url))
        if not batch:
            break
        reviews.extend(batch)
    return reviews


def analyze(reviews, quotes=3):
    reviews = sorted(reviews, key=lambda r: r.get("date", ""), reverse=True)
    neg = [r for r in reviews if r["rating"] <= 2]
    n = len(neg)
    half = n // 2
    newer, older = neg[:half], neg[half:]
    counts = {t: [] for t in THEMES}
    for r in neg:
        for t in themes_of(r.get("title", "") + " " + r.get("text", "")):
            counts[t].append(r)
    rows = []
    for t, hits in counts.items():
        k = len(hits)
        if k == 0:
            continue
        lo, hi = wilson(k, n)
        kn = sum(1 for r in newer if r in hits)
        ko = sum(1 for r in older if r in hits)
        sn = kn / len(newer) if newer else 0
        so = ko / len(older) if older else 0
        trend = "rising" if sn - so > 0.05 else ("falling" if so - sn > 0.05 else "steady")
        ex = []
        for r in hits[:quotes]:
            text = re.sub(r"\s+", " ", (r.get("text") or r.get("title") or "").strip())
            ex.append(text[:160] + ("..." if len(text) > 160 else ""))
        rows.append({"theme": t, "count": k, "share": k / n, "ci_low": lo, "ci_high": hi,
                     "trend": trend, "share_newer": sn, "share_older": so, "examples": ex})
    rows.sort(key=lambda r: (-r["ci_low"], -r["count"]))
    dist = {s: sum(1 for r in reviews if r["rating"] == s) for s in range(1, 6)}
    return {"reviews": len(reviews), "negative": n, "stars": dist,
            "avg_recent": round(sum(r["rating"] for r in reviews) / len(reviews), 2) if reviews else None,
            "themes": rows,
            "untagged_negative": sum(1 for r in neg if not themes_of(r.get("title", "") + " " + r.get("text", "")))}


def render(app, res, top=8):
    lines = ["## %s" % app.get("name", app.get("id"))]
    if app.get("rating"):
        lines.append("Store rating %.1f from %s ratings. Sample: %d most recent reviews, avg %.2f, %d negative (1-2 stars)." % (
            app["rating"], format(app.get("ratings") or 0, ","), res["reviews"], res["avg_recent"] or 0, res["negative"]))
    else:
        lines.append("Sample: %d reviews, %d negative (1-2 stars)." % (res["reviews"], res["negative"]))
    lines.append("")
    lines.append("| weak point | negative reviews | share | 95% CI | trend |")
    lines.append("| --- | --- | --- | --- | --- |")
    for t in res["themes"][:top]:
        lines.append("| %s | %d | %.0f%% | %.0f-%.0f%% | %s |" % (t["theme"], t["count"], t["share"] * 100,
                     t["ci_low"] * 100, t["ci_high"] * 100, t["trend"]))
    lines.append("")
    for t in res["themes"][:3]:
        lines.append("**%s**" % t["theme"])
        for e in t["examples"]:
            lines.append("> %s" % e)
        lines.append("")
    if res["negative"] < 30:
        lines.append("_Fewer than 30 negative reviews: treat the shares as directional._")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Competitor weak points from App Store reviews")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("term")
    s.add_argument("--country", default="us")
    s.add_argument("--limit", type=int, default=10)
    an = sub.add_parser("analyze")
    an.add_argument("ids", nargs="*")
    an.add_argument("--country", default="us")
    an.add_argument("--pages", type=int, default=10)
    an.add_argument("--from-file")
    an.add_argument("--json", action="store_true")
    an.add_argument("--write", action="store_true")
    an.add_argument("--top", type=int, default=8, help="themes to show per app")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[a-zA-Z]{2}", getattr(a, "country", "us") or ""):
        print("error: --country must be a 2-letter store code like us, in, gb", file=sys.stderr)
        return 2
    try:
        if a.cmd == "search":
            for r in search(a.term, a.country, a.limit):
                print("%-12s %-40s %s stars, %s ratings, %s" % (r["id"], r["name"][:40], r["rating"], r["ratings"], r["seller"]))
            return 0
        results = []
        if a.from_file:
            with open(a.from_file) as fh:
                data = json.load(fh)
            apps = data if isinstance(data, list) and data and "reviews" in data[0] else [{"name": os.path.basename(a.from_file), "reviews": data}]
            for app in apps:
                results.append(({k: v for k, v in app.items() if k != "reviews"}, analyze(app["reviews"])))
        else:
            if not a.ids:
                print("error: give app ids or --from-file", file=sys.stderr)
                return 2
            for app_id in a.ids:
                app = lookup(app_id, a.country)
                results.append((app, analyze(fetch_reviews(app_id, a.country, max(1, min(10, a.pages))))))
        if a.json:
            print(json.dumps([{"app": ap_, "result": r} for ap_, r in results], indent=2))
        else:
            report = "# Competitor weak points\n\n" + "\n\n".join(render(ap_, r, a.top) for ap_, r in results) + "\n"
            print(report)
            if a.write:
                os.makedirs("seed", exist_ok=True)
                with open("seed/scout.md", "w") as fh:
                    fh.write(report)
                with open("seed/scout.json", "w") as fh:
                    json.dump([{"app": ap_, "result": r} for ap_, r in results], fh, indent=2)
                print("wrote seed/scout.md and seed/scout.json")
    except (OSError, ValueError) as exc:
        code = 4 if isinstance(exc, OSError) and not isinstance(exc, FileNotFoundError) else 2
        print("error: %s" % exc, file=sys.stderr)
        return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
