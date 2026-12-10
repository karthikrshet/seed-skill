---
name: seed-dataroom
description: >-
  Data Room Builder. Creates the data room folder structure investors expect, for the US or
  India and for seed or Series A (India adds MOA/AOA, DPIIT recognition, PAN/TAN/GST, FC-GPR FEMA
  filings, register of members), then scans it and reports a completeness score weighted by
  priority, what is missing, financials older than 90 days, and files that look like secrets.
  Use when the user says "data room", "due diligence", "what documents do investors need", "DD
  checklist", or after an investor says yes.
argument-hint: "[init | check | index]"
---

# seed-dataroom

```bash
python3 "${CLAUDE_SKILL_DIR}/dataroom.py" init --region in --stage seed
python3 "${CLAUDE_SKILL_DIR}/dataroom.py" check --region in [--min-score 80]
python3 "${CLAUDE_SKILL_DIR}/dataroom.py" index
```

## Steps

1. `init` with the user's region and stage. It writes the folders and a checklist README.
2. The user drops files in. Name files plainly ("Certificate of Incorporation.pdf", "cap-table.xlsx")
   so the matcher finds them.
3. `check` and report the score, the missing must-haves first, and every warning.
4. Before sharing: `index`, and remind the user to share through a data-room tool or a
   view-only folder, never as email attachments.

Never put secrets (.env, keys, passwords) in a data room; the check flags them.
