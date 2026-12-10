---
name: seed-yc
description: >-
  YC Application Reviewer. Reviews a Y Combinator style application answer by answer before it is
  submitted: the 50-character one-liner limit, length per question, specificity (numbers, names,
  time frames on traction), buzzwords and hype, hedging, sentence length, and claims of "no
  competition". Gives a 0-100 readiness score and the three fixes that matter most, and writes a
  fill-in template. Use when the user says "review my YC application", "YC app", "accelerator
  application", "is my one-liner good", or is applying to YC or a similar accelerator.
argument-hint: "[template | review FILE]"
---

# seed-yc

```bash
python3 "${CLAUDE_SKILL_DIR}/yc.py" template > seed/yc.md
python3 "${CLAUDE_SKILL_DIR}/yc.py" review seed/yc.md [--min-score 85]
```

## Steps

1. `template`, then fill the answers with the user in their own voice.
2. `review`. Work through the top fixes first, then the rest.
3. Rewrite with the user: plain words, numbers with time frames, named competitors, short
   sentences. Do not invent traction to fill a gap; say what is missing instead.

YC changes its form over time: check the live application for the current questions. This is a
heuristic reviewer; it catches common mistakes and cannot judge the idea itself.
