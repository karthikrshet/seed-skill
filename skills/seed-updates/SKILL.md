---
name: seed-updates
description: >-
  Investor Updates. Writes the monthly investor update from a metrics file: every KPI with this
  month, change vs last month (percentage points for rates) and progress vs goal, cash, net burn,
  3-month average burn and runway, then highlights, lowlights and specific asks. Warns when there are
  no lowlights or no asks and when runway is under 9 months, and checks the data for gaps first.
  Use when the user says "write my investor update", "monthly update", "update for my angels",
  or "keep investors warm".
argument-hint: "[write | check]"
---

# seed-updates

```bash
python3 "${CLAUDE_SKILL_DIR}/update.py" check --metrics seed/metrics.json
python3 "${CLAUDE_SKILL_DIR}/update.py" write --metrics seed/metrics.json --month 2026-11 --write
python3 "${CLAUDE_SKILL_DIR}/update.py" write --metrics seed/metrics.json --plain   # plain-text email body
```

## Steps

1. Keep `seed/metrics.json` (shape in `metrics.example.json`). Ask the user for this month's
   numbers, highlights, at least one lowlight and 1-3 specific asks.
2. `check`, then `write --write` (saves `seed/updates/<month>.md`).
3. Show the draft. If the user wants it sent, draft it in Gmail for them to review; send only on
   their yes, to the list they confirm.

Good updates are short, regular, honest about bad news and always ask for something specific.
