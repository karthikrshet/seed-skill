---
name: seed-terms
description: >-
  Term Sheet Reader. Does the dilution math exactly and reads term sheets in plain English: what
  a post-money or pre-money SAFE owns, how SAFEs convert at a priced round (cap price vs discount
  price, solved together with the option-pool shuffle), the full pro-forma cap table, the effective
  pre-money, and an exit waterfall showing who gets what at any exit value with liquidation
  preferences, participation and caps. Scans a term sheet for 20 known traps with a severity and the
  question to ask a lawyer, including India-specific FEMA pricing and CCPS terms. Not legal advice.
  Use when the user says "read this term sheet", "how much do I own after", "what does this SAFE
  mean", "is this a good deal", "liquidation preference", "option pool shuffle", or "what do I get
  if we sell for X".
argument-hint: "[safe | round | waterfall | scan FILE]"
---

# seed-terms

**Not legal, tax or investment advice.** Arithmetic and a rule-based reader. A startup lawyer
reads every document before anything is signed.

```bash
python3 "${CLAUDE_SKILL_DIR}/terms.py" safe --investment 500k --cap 10m
python3 "${CLAUDE_SKILL_DIR}/terms.py" safe --investment 500k --cap 10m --other 250k@8m
python3 "${CLAUDE_SKILL_DIR}/terms.py" round --pre 8m --raise 2m --pool 10 --shares 9m --safe Angel=500k@10m:20
python3 "${CLAUDE_SKILL_DIR}/terms.py" waterfall --cap-table cap.json --exit 10m --exit 50m
python3 "${CLAUDE_SKILL_DIR}/terms.py" scan term-sheet.txt          # exit 3 = a HIGH flag
python3 "${CLAUDE_SKILL_DIR}/terms.py" safe --investment 500k --cap 10m --json   # --json on safe, round, waterfall, scan
python3 "${CLAUDE_SKILL_DIR}/terms.py" round --pre 8cr --raise 2cr --pool 10 --shares 10l --region in
```

## The method

- **Post-money SAFE** (YC standard): owns investment / post-money cap. At the priced round it
  converts at the lower of the cap price (cap / company capitalization incl. all SAFEs and the
  existing pool, excluding the round's pool top-up) and the discount price.
- **Pre-money SAFE**: cap price = cap / pre-round capitalization excluding converting securities;
  later SAFEs dilute it too.
- **Priced round**: the pool target is a share of post-money; the top-up is carved out of the
  pre-money (the shuffle), so existing holders pay for it. SAFE conversion, the pool and the price
  depend on each other; the tool solves them together on exact fractions and floors shares at the end.
- **Waterfall**: preferences paid by seniority (pari passu within a level), then the rest to
  common and converted / participating shares; participation caps honoured; each non-participating
  class converts when that pays more, iterated to a stable result.
- **Scanner**: 20 rules (liquidation preference over 1x, participation, full ratchet, redemption,
  cumulative dividends, board control, vetoes, long no-shop, exploding offer, vesting reset,
  personal guarantees, super pro rata, MFN, pool in the pre-money, FEMA pricing, CCPS terms...).

## Cap table file for `waterfall`

```json
{"classes": [
  {"name": "Common", "shares": 8000000},
  {"name": "Seed", "shares": 2000000, "invested": 2000000, "multiple": 1, "participating": false, "seniority": 0}
]}
```
