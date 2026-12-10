---
name: seed-deck
description: >-
  Pitch Deck Designer. Turns the plan into a 12-slide pitch deck (title, problem, solution, why
  now, market, traction, competition, business model, go-to-market, team, financials, the ask) as
  one self-contained HTML file: no external fonts or scripts, keyboard and click navigation,
  full-screen, and one slide per page when printed to PDF. Three themes. Lints every slide for word
  count and for missing numbers where investors expect them. Use when the user says "make a pitch
  deck", "slides for investors", "turn the plan into a deck", or "export the deck to PDF".
argument-hint: "[build | lint]"
---

# seed-deck

```bash
python3 "${CLAUDE_SKILL_DIR}/deck.py" build --theme ink      # seed/deck.html (ink | paper | forest)
python3 "${CLAUDE_SKILL_DIR}/deck.py" lint
python3 "${CLAUDE_SKILL_DIR}/deck.py" themes
```

## Steps

1. Make sure `seed/company.json` exists (seed-plan). Model, market, scout and metrics outputs are
   used when present.
2. `build`, then fix every lint issue: a slide over 60 words, or a market / traction / business
   model / ask slide with no number.
3. Give the user the file. To make a PDF: open it in a browser and print; each slide is a page.

## Rules

- One idea per slide, a number wherever possible, no buzzwords.
- The financials slide always carries "projections, not a forecast".
- If the session offers a dedicated Slides artifact type and the user wants an editable deck,
  use the content from `seed/plan.md` there instead.
