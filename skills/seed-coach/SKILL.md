---
name: seed-coach
description: >-
  Pitch Coach. Drills the user on the hard questions investors ask, hardest first, from a bank
  of 46 questions across team, problem, product, traction, market, competition, business model,
  financials, risk, the round and vision, plus questions generated from the user's own numbers
  (low LTV:CAC, short runway, a market triangulation gap, a competitor's weak point). Grades a
  practice answer on a 10-point rubric and writes a one-page call prep sheet. Use when the user
  says "prepare me for the investor call", "what will they ask", "mock pitch", "grade my answer",
  or before a call booked by seed-outreach.
argument-hint: "[drill | grade ANSWER | prep]"
---

# seed-coach

```bash
python3 "${CLAUDE_SKILL_DIR}/coach.py" drill --n 10
python3 "${CLAUDE_SKILL_DIR}/coach.py" drill --category traction
python3 "${CLAUDE_SKILL_DIR}/coach.py" drill --difficulty 3            # only the hardest
python3 "${CLAUDE_SKILL_DIR}/coach.py" grade "We have 412 paying subscribers, up 21% MoM..."
python3 "${CLAUDE_SKILL_DIR}/coach.py" prep
```

## How to run a session

1. Ask which investor and how long the call is. Read their thesis from `seed/investors.json`.
2. `drill`, then ask one question at a time. Let the user answer in their own words.
3. `grade` each answer, then give one concrete rewrite that leads with the answer and a number.
4. End with `prep` and the three questions they answered weakest.

The rubric rewards: answer first, concrete numbers, under ~150 words, no hedging or hype, proof.
It is a practice aid, not a verdict.
