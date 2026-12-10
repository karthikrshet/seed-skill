#!/usr/bin/env python3
"""seed-deck: a 12-slide pitch deck as one self-contained HTML file.

    python3 deck.py build [--dir seed] [--theme ink|paper|forest] [--out seed/deck.html]
    python3 deck.py lint  [--dir seed]        # slide-by-slide word counts and missing content
    python3 deck.py themes                    # list the themes

Reads seed/company.json, and seed/model.json, seed/market-result.json, seed/scout.json and
seed/metrics.json when present. No external fonts, scripts or images: the file works offline,
presents full-screen (arrow keys, space, F for fullscreen) and prints one slide per page to PDF.

Slides: title, problem, solution, why now, market, product / traction, competition,
business model, go-to-market, team, financials, the ask.
Lint: a slide over 60 words is flagged (an investor reads a slide in ~10 seconds), and so is a
slide with no number on it where investors expect one (market, traction, business model, ask).
"""

import argparse
import html
import json
import os
import re
import sys

THEMES = {
    "ink": {"bg": "#0f1115", "fg": "#eef0f3", "muted": "#9aa3ad", "accent": "#7dd3a8", "card": "#181b22"},
    "paper": {"bg": "#fbfaf7", "fg": "#16181d", "muted": "#5c6470", "accent": "#2d6cdf", "card": "#f0eee8"},
    "forest": {"bg": "#0e1a14", "fg": "#ecf3ee", "muted": "#9fb5a8", "accent": "#e8c468", "card": "#15261d"},
}
NEEDS_NUMBER = {"market", "traction", "business", "ask"}


def load(d, name):
    p = os.path.join(d, name)
    if os.path.exists(p):
        with open(p) as fh:
            return json.load(fh)
    return None


def money(x, cur="USD"):
    sym = "₹" if cur == "INR" else "$"
    x = float(x)
    for dv, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= dv:
            v = x / dv
            return "%s%s%s" % (sym, ("%.1f" % v).rstrip("0").rstrip("."), s)
    return "%s%.0f" % (sym, x)


def as_list(v):
    if not v:
        return []
    return v if isinstance(v, list) else [v]


def slides_from(d):
    c = load(d, "company.json")
    if not c:
        raise ValueError("no %s/company.json: run seed-plan init first" % d)
    cur = c.get("currency", "USD")
    model, market = load(d, "model.json"), load(d, "market-result.json")
    scout, metrics = load(d, "scout.json"), load(d, "metrics.json")
    S = []
    S.append({"key": "title", "kind": "title", "title": c.get("company", ""), "sub": c.get("one_liner", ""),
              "foot": c.get("contact", "")})
    S.append({"key": "problem", "title": "The problem", "bullets": as_list(c.get("problem"))})
    S.append({"key": "solution", "title": c.get("company", "") + " fixes it", "bullets": as_list(c.get("solution"))})
    if c.get("why_now"):
        S.append({"key": "why_now", "title": "Why now", "bullets": as_list(c["why_now"])})
    stats = []
    if market:
        stats = [("TAM", money(market["tam"][1], cur)), ("SAM", money(market["sam"][1], cur))]
        if market.get("som"):
            stats.append(("SOM", money(market["som"][1], cur)))
    S.append({"key": "market", "title": "Market", "stats": stats, "bullets": as_list(c.get("market"))})
    tr = []
    if metrics:
        for k in metrics.get("kpis", [])[:3]:
            vals = k.get("values", {})
            if vals:
                ms = sorted(vals)
                v = vals[ms[-1]]
                label = money(v, cur) if k.get("unit") == "money" else ("%.0f%%" % v if k.get("unit") == "pct" else format(int(v), ","))
                tr.append((k["name"], label))
    S.append({"key": "traction", "title": "Traction", "stats": tr, "bullets": as_list(c.get("traction"))})
    comp = as_list(c.get("competition"))
    if scout:
        for e in scout[:3]:
            th = (e.get("result", {}).get("themes") or [])[:1]
            if th:
                comp.append("%s users: %.0f%% of 1-2 star reviews are about %s" % (e["app"].get("name"), th[0]["share"] * 100, th[0]["theme"]))
    S.append({"key": "competition", "title": "Competition", "bullets": comp})
    bm_stats = []
    if model:
        u = model["summary"]["unit"]
        bm_stats = [("LTV : CAC", "%sx" % u["ltv_to_cac"]), ("CAC payback", "%s mo" % u["cac_payback_months"]),
                    ("Gross profit / customer / mo", money(u["gross_profit_per_customer_month"], cur))]
    S.append({"key": "business", "title": "Business model", "stats": bm_stats, "bullets": as_list(c.get("business_model"))})
    S.append({"key": "gtm", "title": "Go-to-market", "bullets": as_list(c.get("gtm"))})
    S.append({"key": "team", "title": "Team", "bullets": as_list(c.get("team"))})
    fin = []
    chart = None
    if model:
        s = model["summary"]
        fin = [("Revenue Y1", money(s["revenue_y1"], cur)), ("Revenue Y3", money(s["revenue_y3"], cur)),
               ("Break-even", "month %d" % s["breakeven_month"] if s["breakeven_month"] else "> 36 mo")]
        chart = [m["revenue"] for m in model.get("months", [])]
    S.append({"key": "financials", "title": "Financials", "stats": fin, "chart": chart,
              "foot": "Projections from our own assumptions, not a forecast."})
    ask = []
    if c.get("raise"):
        ask.append(("Raising", money(c["raise"], cur)))
    uof = c.get("use_of_funds") or {}
    tot = sum(uof.values()) or 1
    S.append({"key": "ask", "title": "The ask", "stats": ask,
              "bullets": ["%s: %.0f%%" % (k.capitalize(), v / tot * 100) for k, v in uof.items()] + as_list(c.get("milestones"))})
    return S, c


def lint(slides):
    issues = []
    for i, s in enumerate(slides, 1):
        text = " ".join([s.get("title", ""), s.get("sub", "")] + s.get("bullets", []) + ["%s %s" % x for x in s.get("stats", [])])
        wc = len(text.split())
        if wc > 60:
            issues.append("slide %d (%s): %d words; keep it under 60" % (i, s["key"], wc))
        if s["key"] in NEEDS_NUMBER and not re.search(r"\d", text):
            issues.append("slide %d (%s): no number; investors expect one here" % (i, s["key"]))
        if s["key"] not in ("title", "financials") and not s.get("bullets") and not s.get("stats"):
            issues.append("slide %d (%s): empty" % (i, s["key"]))
    return issues


def sparkline(values, w=760, h=180, color="#7dd3a8"):
    if not values:
        return ""
    mx = max(values) or 1
    n = len(values)
    pts = " ".join("%.1f,%.1f" % (i * w / (n - 1 if n > 1 else 1), h - v / mx * (h - 10)) for i, v in enumerate(values))
    return ('<svg viewBox="0 0 %d %d" class="chart" role="img" aria-label="Monthly revenue, 36 months">'
            '<polyline fill="none" stroke="%s" stroke-width="3" points="%s"/></svg>' % (w, h, color, pts))


def render(slides, c, theme="ink"):
    t = THEMES[theme]
    e = html.escape
    parts = []
    for i, s in enumerate(slides):
        inner = []
        if s.get("kind") == "title":
            inner.append('<h1 class="big">%s</h1><p class="sub">%s</p>' % (e(s["title"]), e(s.get("sub", ""))))
        else:
            inner.append("<h2>%s</h2>" % e(s["title"]))
        if s.get("stats"):
            inner.append('<div class="stats">' + "".join(
                '<div class="stat"><div class="v">%s</div><div class="l">%s</div></div>' % (e(v), e(l)) for l, v in s["stats"]) + "</div>")
        if s.get("chart"):
            inner.append(sparkline(s["chart"], color=t["accent"]))
        if s.get("bullets"):
            inner.append("<ul>" + "".join("<li>%s</li>" % e(b) for b in s["bullets"]) + "</ul>")
        if s.get("foot"):
            inner.append('<p class="foot">%s</p>' % e(s["foot"]))
        parts.append('<section class="slide" id="s%d"><div class="pad">%s</div><div class="num">%d / %d</div></section>' % (
            i + 1, "".join(inner), i + 1, len(slides)))
    css = """
*{box-sizing:border-box}html,body{margin:0;background:%(bg)s;color:%(fg)s;font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.slide{width:100vw;height:100vh;display:none;position:relative;overflow:hidden}
.slide.on{display:flex;align-items:center}
.pad{padding:6vh 8vw;width:100%%}
h1.big{font-size:clamp(40px,8vw,110px);margin:0;letter-spacing:-.02em}
.sub{font-size:clamp(18px,2.4vw,32px);color:%(muted)s;max-width:40ch}
h2{font-size:clamp(28px,4vw,56px);margin:0 0 4vh;letter-spacing:-.01em}
h2::after{content:"";display:block;width:64px;height:5px;background:%(accent)s;margin-top:18px;border-radius:3px}
ul{font-size:clamp(18px,2.2vw,30px);line-height:1.45;max-width:46ch;padding-left:1.1em}
li{margin:.35em 0}li::marker{color:%(accent)s}
.stats{display:flex;gap:2vw;flex-wrap:wrap;margin-bottom:3vh}
.stat{background:%(card)s;border-radius:14px;padding:2.2vh 2vw;min-width:16vw}
.stat .v{font-size:clamp(28px,4.4vw,64px);font-weight:700;color:%(accent)s}
.stat .l{color:%(muted)s;font-size:clamp(13px,1.3vw,18px);margin-top:6px}
.chart{width:min(80vw,900px);height:auto;margin-top:2vh}
.foot{color:%(muted)s;font-size:14px;margin-top:3vh}
.num{position:absolute;right:3vw;bottom:3vh;color:%(muted)s;font-size:13px}
.progress{position:fixed;left:0;top:0;height:3px;background:%(accent)s;transition:width .2s}
@media print{.progress{display:none}@page{size:1600px 900px;margin:0}.slide{display:flex!important;width:1600px;height:900px;page-break-after:always}}
""" % t
    js = """
const S=[...document.querySelectorAll('.slide')];let i=Math.max(0,(parseInt(location.hash.slice(2))||1)-1);
const P=document.querySelector('.progress');
function go(n){i=Math.min(S.length-1,Math.max(0,n));S.forEach((s,k)=>s.classList.toggle('on',k===i));
P.style.width=((i+1)/S.length*100)+'%';history.replaceState(null,'','#s'+(i+1))}
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key))go(i+1);if(['ArrowLeft','PageUp'].includes(e.key))go(i-1);
if(e.key==='Home')go(0);if(e.key==='End')go(S.length-1);if(e.key==='f')document.documentElement.requestFullscreen?.()});
addEventListener('click',e=>go(e.clientX>innerWidth/3?i+1:i-1));go(i);
"""
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s pitch deck</title><style>%s</style></head><body>%s<script>%s</script></body></html>\n' % (
                e(c.get("company", "")), css, '<div class="progress"></div>' + "".join(parts), js))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pitch deck generator")
    ap.add_argument("cmd", choices=["build", "lint", "themes"])
    ap.add_argument("--dir", default="seed")
    ap.add_argument("--theme", choices=list(THEMES), default="ink")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.cmd == "themes":
        for name, t in THEMES.items():
            print("%-8s background %s, accent %s" % (name, t["bg"], t["accent"]))
        return 0
    try:
        slides, c = slides_from(a.dir)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    issues = lint(slides)
    if a.cmd == "lint":
        for i in issues:
            print("- " + i)
        print("%d slides, %d issues" % (len(slides), len(issues)))
        return 0
    out = a.out or os.path.join(a.dir, "deck.html")
    with open(out, "w") as fh:
        fh.write(render(slides, c, a.theme))
    print("wrote %s (%d slides). Open it, press F for full screen; print to PDF for a file." % (out, len(slides)))
    for i in issues:
        print("! " + i)
    return 0


if __name__ == "__main__":
    sys.exit(main())
