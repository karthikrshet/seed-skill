#!/usr/bin/env python3
"""seed-yc: review a YC-style application before you submit it.

    python3 yc.py template > seed/yc.md        # the questions, as a markdown file to fill in
    python3 yc.py review seed/yc.md [--json]    # score every answer and say what to fix

The answers file is markdown: one "## <question key>" heading per answer (see `template`).
Checks per answer
  - hard limits (the one-liner must fit in 50 characters)
  - length against a sensible range for that question (YC partners read fast)
  - specificity: numbers, names, dates; answers without any are flagged
  - buzzwords and hype ("revolutionary", "AI-powered platform", "Uber for")
  - hedging ("we hope", "we believe", "potentially")
  - plain-English test: average sentence length under 25 words
  - for progress / traction: a metric with a time frame ("in the last 4 weeks")
Overall: a 0-100 readiness score, and the three fixes that matter most.

YC changes its form from time to time; check the live application for the exact questions.
Heuristics only: it catches the common mistakes, it cannot judge your idea.
"""

import argparse
import json
import re
import sys

QUESTIONS = [
    ("one_liner", "Describe what your company does in 50 characters or less.", 3, 12, {"max_chars": 50}),
    ("what", "What is your company going to make? Please describe your product and what it does or will do.", 25, 200, {}),
    ("why_you", "Why did you pick this idea to work on? Do you have domain expertise in this area?", 20, 200, {}),
    ("users_need", "How do you know people need what you're making?", 15, 180, {"needs_number": True}),
    ("competitors", "Who are your competitors? What do you understand about your business that they don't?", 20, 220, {"needs_names": True}),
    ("money", "How do or will you make money? How much could you make?", 15, 160, {"needs_number": True}),
    ("progress", "How far along are you? Users, revenue, growth rate.", 8, 160, {"needs_number": True, "needs_timeframe": True}),
    ("founders", "Who writes code, or does other technical work on your product? How long have the founders known each other?", 10, 160, {}),
    ("commitment", "Are you looking for a co-founder / is anyone not full-time? Will you commit full-time?", 5, 100, {}),
    ("surprising", "What's something surprising or unintuitive you have learned about your market or users?", 12, 150, {}),
]
BUZZ = ["revolutionary", "revolutionize", "disrupt", "disruptive", "game-changer", "game changing", "cutting-edge",
        "next-gen", "next generation", "synergy", "leverage", "best-in-class", "world-class", "seamless", "holistic",
        "paradigm", "ai-powered platform", "one-stop", "uber for", "end-to-end solution", "innovative", "robust"]
HEDGE = ["we hope", "we believe", "potentially", "hopefully", "we think", "might be able", "could possibly", "aim to"]
TIMEFRAME = (r"\b(last|past|this|per|each|every|since|in)\s+(\d+\s+)?(day|week|month|quarter|year)s?\b"
             r"|\b(mom|wow|month[- ]over[- ]month|week[- ]over[- ]week)\b|\b20\d\d\b")


def template():
    lines = ["# YC application draft", ""]
    for key, q, lo, hi, _ in QUESTIONS:
        lines += ["## %s" % key, "<!-- %s (aim for %d-%d words) -->" % (q, lo, hi), "", ""]
    return "\n".join(lines)


def parse(md):
    answers, key, buf = {}, None, []
    for line in md.splitlines():
        m = re.match(r"^##\s+([a-z_]+)\s*$", line.strip())
        if m:
            if key:
                answers[key] = "\n".join(buf).strip()
            key, buf = m.group(1), []
        elif key is not None:
            buf.append(line)
    if key:
        answers[key] = "\n".join(buf).strip()
    return {k: re.sub(r"<!--.*?-->", "", v, flags=re.S).strip() for k, v in answers.items()}


def review_answer(key, text, lo, hi, rules):
    issues, score = [], 100
    words = re.findall(r"\S+", text)
    wc = len(words)
    if not text:
        return {"key": key, "score": 0, "words": 0, "chars": 0, "issues": ["Missing answer."]}
    if rules.get("max_chars") and len(text) > rules["max_chars"]:
        issues.append("Over the %d-character limit (%d). Cut words, not meaning." % (rules["max_chars"], len(text)))
        score -= 50
    if wc < lo:
        issues.append("Thin: %d words; aim for at least %d." % (wc, lo))
        score -= 20
    elif wc > hi:
        issues.append("Long: %d words; partners skim, aim for under %d." % (wc, hi))
        score -= 15
    low = text.lower()
    b = sorted({w for w in BUZZ if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)})
    if b:
        issues.append("Buzzwords: %s. Say what it does in plain words." % ", ".join(b))
        score -= min(30, 10 * len(b))
    h = [w for w in HEDGE if w in low]
    if h:
        issues.append("Hedging: %s. State facts and plans directly." % ", ".join(h))
        score -= 10
    if rules.get("needs_number") and not re.search(r"\d", text):
        issues.append("No numbers. Give a metric: users, revenue, interviews, growth rate.")
        score -= 25
    if rules.get("needs_timeframe") and re.search(r"\d", text) and not re.search(TIMEFRAME, low):
        issues.append("Numbers without a time frame. Say 'in the last 4 weeks' or 'MoM'.")
        score -= 10
    if rules.get("needs_names") and not re.search(r"\b[A-Z][a-zA-Z0-9]+", text.split(".", 1)[-1] if "." in text else text):
        issues.append("Name actual competitors. 'No competitors' is a red flag.")
        score -= 20
    if re.search(r"\bno (real |direct )?competit", low):
        issues.append("Claims no competition. There is always an alternative, even a spreadsheet.")
        score -= 20
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if sentences:
        avg = wc / len(sentences)
        if avg > 25 and key != "one_liner":
            issues.append("Long sentences (avg %.0f words). Break them up." % avg)
            score -= 10
    return {"key": key, "score": max(0, score), "words": wc, "chars": len(text), "issues": issues}


def review(md):
    answers = parse(md)
    results = []
    for key, _q, lo, hi, rules in QUESTIONS:
        results.append(review_answer(key, answers.get(key, ""), lo, hi, rules))
    weights = {"one_liner": 2, "progress": 2, "users_need": 1.5, "what": 1.5}
    total = sum(r["score"] * weights.get(r["key"], 1) for r in results)
    overall = round(total / sum(weights.get(k, 1) for k, *_ in QUESTIONS))
    fixes = sorted((r for r in results if r["issues"]), key=lambda r: r["score"])[:3]
    return {"overall": overall, "answers": results,
            "top_fixes": ["%s: %s" % (r["key"], r["issues"][0]) for r in fixes]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="YC application reviewer")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template")
    r = sub.add_parser("review")
    r.add_argument("file")
    r.add_argument("--json", action="store_true")
    r.add_argument("--min-score", type=int, help="exit 1 when readiness is below this")
    a = ap.parse_args(argv)
    if a.cmd == "template":
        print(template())
        return 0
    try:
        with open(a.file, encoding="utf-8") as fh:
            res = review(fh.read())
    except FileNotFoundError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    below = a.min_score is not None and res["overall"] < a.min_score
    if a.json:
        print(json.dumps(res, indent=2))
        return 1 if below else 0
    print("Readiness: %d/100\n" % res["overall"])
    for r in res["answers"]:
        size = "%d chars" % r["chars"] if r["key"] == "one_liner" else "%d words" % r["words"]
        print("%-12s %3d  (%s)" % (r["key"], r["score"], size))
        for i in r["issues"]:
            print("               - " + i)
    if res["top_fixes"]:
        print("\nFix first:")
        for f in res["top_fixes"]:
            print("  " + f)
    return 1 if below else 0


if __name__ == "__main__":
    sys.exit(main())
