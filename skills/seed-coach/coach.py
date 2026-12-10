#!/usr/bin/env python3
"""seed-coach: drill the hard investor questions, tailored to your own numbers.

    python3 coach.py drill [--n 10] [--category traction] [--seed 7]   # questions, hardest first
    python3 coach.py grade "your spoken answer as text" [--question ID] # rubric feedback on one answer
    python3 coach.py prep                                               # a one-page call prep sheet

Tailoring: reads seed/model.json, seed/market-result.json and seed/scout.json when they exist and
adds questions an investor would ask about YOUR weak spots (low LTV:CAC, short runway, high churn,
a competitor's strength, an aggressive SOM...).

Grading rubric (0-10): leads with the answer, uses a concrete number, short enough to say in
under 60 seconds (~150 words), no hedging filler, names a next step or proof. It is a heuristic
coach, not a judge: practice out loud.
"""

import argparse
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = os.path.join(HERE, "questions.json")
ASK_THEM = ["How do you usually work with founders in the first year?", "What would you need to see to lead?",
            "Who else should we talk to?", "What are the next steps and timeline?"]
HEDGES = ["i think", "maybe", "kind of", "sort of", "hopefully", "basically", "probably", "we believe",
          "i guess", "to be honest", "like,", "obviously", "revolutionary", "disrupt", "synergy", "world-class"]


def load_json(path):
    if os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    return None


def tailored(seed_dir="seed"):
    qs = []
    m = load_json(os.path.join(seed_dir, "model.json"))
    if m:
        s = m.get("summary", {})
        u = s.get("unit", {})
        if u.get("ltv_to_cac") is not None and u["ltv_to_cac"] < 3:
            qs.append(("unit", "Your LTV:CAC is %.1fx. What changes to get it above 3x, and by when?" % u["ltv_to_cac"], 3))
        if s.get("runway_months", 36) < 18:
            qs.append(("risk", "You have %d months of runway after this round. What milestone do you hit before the next raise?" % s["runway_months"], 3))
        if not s.get("default_alive", True):
            qs.append(("risk", "On your own model you never break even before the money runs out. Why should I fund that?", 3))
        if s.get("breakeven_month"):
            qs.append(("financials", "You break even in month %d. Which two assumptions does that depend on most?" % s["breakeven_month"], 2))
        if u.get("cac_payback_months") and u["cac_payback_months"] > 12:
            qs.append(("unit", "CAC payback is %.0f months. How do you fund growth until it pays back?" % u["cac_payback_months"], 2))
    mk = load_json(os.path.join(seed_dir, "market-result.json"))
    if mk:
        if mk.get("triangulation_ratio", 1) > 2:
            qs.append(("market", "Your top-down and bottom-up market sizes disagree by %.1fx. Which one is right?" % mk["triangulation_ratio"], 3))
        if mk.get("flags"):
            qs.append(("market", "Where does your market number come from, exactly? Walk me through the source.", 2))
    sc = load_json(os.path.join(seed_dir, "scout.json"))
    if sc:
        for entry in sc[:3]:
            name = entry.get("app", {}).get("name")
            th = (entry.get("result", {}).get("themes") or [{}])[0].get("theme")
            if name and th:
                qs.append(("competition", "%s users complain most about %s. Why won't you have the same problem at scale?" % (name, th), 3))
    return [{"id": "t%d" % i, "category": c, "q": q, "difficulty": d, "tailored": True} for i, (c, q, d) in enumerate(qs, 1)]


def drill(n=10, category=None, seed=None, seed_dir="seed", difficulty=None):
    with open(BANK) as fh:
        bank = json.load(fh)
    qs = tailored(seed_dir) + bank
    if category:
        qs = [q for q in qs if q["category"] == category]
    if difficulty:
        qs = [q for q in qs if q["difficulty"] >= difficulty]
    rnd = random.Random(seed)
    tailored_q = [q for q in qs if q.get("tailored")]
    rest = [q for q in qs if not q.get("tailored")]
    rnd.shuffle(rest)
    rest.sort(key=lambda q: -q["difficulty"])
    return (tailored_q + rest)[:n]


def grade(answer, question=None):
    text = answer.strip()
    words = re.findall(r"[A-Za-z0-9%$₹.,']+", text)
    wc = len(words)
    low = text.lower()
    notes, score = [], 0
    first = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    if len(first.split()) <= 25 and not first.lower().startswith(("so ", "well", "that's a great question", "great question")):
        score += 2
    else:
        notes.append("Lead with the answer in one short sentence, then support it.")
    nums = re.findall(r"(\$|₹)?\d[\d,.]*\s*(%|k|m|x|cr|lakh|users|customers|months)?", text, re.I)
    if nums:
        score += 3 if len(nums) >= 2 else 2
    else:
        notes.append("Add a concrete number: a metric, a date, a price, a percentage.")
    if 25 <= wc <= 150:
        score += 2
    elif wc > 150:
        notes.append("Too long to say in a minute (%d words). Cut to ~100." % wc)
    else:
        notes.append("Too short to be convincing (%d words)." % wc)
    found = [h for h in HEDGES if h in low]
    if not found:
        score += 2
    else:
        notes.append("Drop filler and hype: %s." % ", ".join(sorted(set(found))))
    if re.search(r"\b(because|for example|for instance|e\.g\.|we tested|we saw|data|customers told|pilot|signed|paying)\b", low):
        score += 1
    else:
        notes.append("Back it with proof: an example, a test you ran, what customers did.")
    return {"score": score, "out_of": 10, "words": wc, "notes": notes or ["Strong answer. Now say it out loud in under 45 seconds."]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pitch coach")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("drill")
    d.add_argument("--n", type=int, default=10)
    d.add_argument("--category")
    d.add_argument("--seed", type=int)
    d.add_argument("--json", action="store_true")
    d.add_argument("--difficulty", type=int, choices=[1, 2, 3], help="only questions at least this hard")
    g = sub.add_parser("grade")
    g.add_argument("answer")
    g.add_argument("--question")
    g.add_argument("--json", action="store_true")
    sub.add_parser("prep")
    a = ap.parse_args(argv)
    if a.cmd == "drill":
        qs = drill(a.n, a.category, a.seed, difficulty=a.difficulty)
        if a.json:
            print(json.dumps(qs, indent=2))
        for i, q in enumerate(qs if not a.json else [], 1):
            tag = " (from your numbers)" if q.get("tailored") else ""
            print("%2d. [%s] %s%s" % (i, q["category"], q["q"], tag))
            if q.get("tip"):
                print("      tip: %s" % q["tip"])
    elif a.cmd == "grade":
        r = grade(a.answer, a.question)
        if a.json:
            print(json.dumps(r, indent=2))
            return 0
        print("score %d/10 (%d words)" % (r["score"], r["words"]))
        for n in r["notes"]:
            print("  - " + n)
    else:
        qs = drill(8)
        print("# Call prep\n\nOpen with: who you are, what you do in one line, the one number that matters.\n")
        print("## Expect these\n")
        for q in qs:
            print("- " + q["q"])
        print("\n## Ask them\n")
        for q in ASK_THEM:
            print("- " + q)
    return 0


if __name__ == "__main__":
    sys.exit(main())
