---
name: seed-plan
description: >-
  Business Planner. Writes the nine-section business plan (summary, problem, solution, market,
  competition, business model, go-to-market, team, financials and the ask) from the user's own
  words and the outputs of seed-model, seed-market and seed-scout, then cross-checks every number:
  the raise matches the model, use of funds adds up, year-3 revenue fits inside the SOM, traction
  claims match the metrics file. Use when the user says "write a business plan", "one-pager",
  "investment memo", "check my numbers are consistent", or before building the deck.
argument-hint: "[init | build | check]"
---

# seed-plan

The plan is the single source of truth the deck and the emails quote from, so it must agree with
the model and the market sizing. That is what the cross-checks are for.

```bash
python3 "${CLAUDE_SKILL_DIR}/plan.py" init            # seed/company.json
python3 "${CLAUDE_SKILL_DIR}/plan.py" build --write   # seed/plan.md
python3 "${CLAUDE_SKILL_DIR}/plan.py" check           # exit 1 when a cross-check fails
```

## Steps

1. `init`, then interview the user for each section of `seed/company.json`. Keep their words;
   tighten them, do not inflate them.
2. Run seed-model and seed-market first when their outputs are missing.
3. `build --write`, then fix every FAIL before calling the plan done.

## Rules

- No claim without a source or a number behind it. Replace adjectives with figures.
- A failed cross-check is reported plainly with both numbers; the user decides which is right.
