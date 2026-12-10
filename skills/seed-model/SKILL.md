---
name: seed-model
description: >-
  Financial Modeler. Builds the 36-month operating model for SaaS or marketplace businesses:
  customers with monthly churn, revenue, gross profit, a hiring plan with start months, CAC-driven
  marketing, staged fundraising, cash, runway, break-even and Paul Graham's "default alive" test.
  Runs bear / base / bull scenarios and a +/-20% sensitivity tornado that shows which assumption
  moves the outcome most, and computes LTV, CAC payback and burn multiple with warnings. Use when the
  user says "financial model", "runway", "burn", "when do we break even", "how much should we
  raise", "unit economics", or before the plan and the deck.
argument-hint: "[init | run | scenarios | sensitivity | funds]"
---

# seed-model

A model founders can defend line by line: every number is a formula on an assumption the user
chose, and the same assumptions always give the same output.

```bash
python3 "${CLAUDE_SKILL_DIR}/model.py" init                 # seed/assumptions.json
python3 "${CLAUDE_SKILL_DIR}/model.py" run --write          # seed/model.json + seed/model.csv
python3 "${CLAUDE_SKILL_DIR}/model.py" scenarios            # bear / base / bull
python3 "${CLAUDE_SKILL_DIR}/model.py" sensitivity          # what matters most
python3 "${CLAUDE_SKILL_DIR}/model.py" funds                # use of funds adds up?
```

## Steps

1. `init`, then walk the user through `seed/assumptions.json`: business model, price, take rate or
   ARPA, churn, CAC, the team plan, opex and the raise. Ask; never guess a number silently.
2. `run --write`, then `scenarios` and `sensitivity`.
3. Report: revenue by year, exit ARR, peak burn, break-even month, runway, default alive, unit
   economics, and every warning. Name the top two sensitivity drivers: those are what investors
   will push on.

## Rules

- It is a plan, not a forecast: say so wherever the numbers are shown.
- LTV is capped at 60 months of customer life.
- A raise that leaves under 18 months of runway, or a model that is not default alive, is
  flagged to the user directly.
