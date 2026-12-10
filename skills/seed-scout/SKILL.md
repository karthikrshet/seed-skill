---
name: seed-scout
description: >-
  Competitor Scout. Finds competitors' weak points in their own App Store reviews: reads up to
  500 of each rival app's most recent reviews through Apple's free public feeds, tags every 1-2
  star review by complaint theme (pricing, cancellations, bugs, support, refunds, reliability...),
  and ranks the themes by a 95% Wilson confidence interval so small samples cannot mislead. Shows
  whether each complaint is rising or falling and quotes real reviews. Use when the user says "find
  my competitors' weak points", "what do users hate about X", "research competitors", "what
  should we do better than X", or before writing the competition slide.
argument-hint: "[search TERM | analyze APP_ID...]"
---

# seed-scout

The fastest honest competitor research there is: the competitor's own unhappy users. One-star
reviews say what a company will not put on its website.

`${CLAUDE_SKILL_DIR}` is this skill's folder.

```bash
python3 "${CLAUDE_SKILL_DIR}/scout.py" search "meal subscription" --country in   # find app ids
python3 "${CLAUDE_SKILL_DIR}/scout.py" analyze 1234567890 987654321 --country in --write
python3 "${CLAUDE_SKILL_DIR}/scout.py" analyze --from-file saved-reviews.json      # offline
python3 "${CLAUDE_SKILL_DIR}/scout.py" analyze 1234567890 --top 3                # fewer themes
```

## Steps

1. Ask for the user's idea and 2-4 competitors if they did not name them. Use `search` to find
   the app ids; confirm the right apps with the user when names are ambiguous.
2. Run `analyze` with `--write`. It saves `seed/scout.md` and `seed/scout.json`
   (seed-plan, seed-deck and seed-coach read the JSON).
3. Report the top 3 weak points per competitor with the count, the share, the interval and the
   trend, and one short quote each. Then say, in one line per weak point, how the user's product
   could win on it.

## Method and honesty rules

- Negative = 1-2 stars. Themes come from a curated lexicon matched on word boundaries.
- Rank by the interval's lower bound, not the raw share. Say "about 30% (24-37%)", never just "30%".
- Fewer than 30 negative reviews: call the result directional.
- Reviews skew negative and recent: this is a list of complaints, not a market survey.
- If the network is blocked (exit 4), say so and offer `--from-file` with reviews the user pastes.
