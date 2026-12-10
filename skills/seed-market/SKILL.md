---
name: seed-market
description: >-
  Market Sizer. Sizes TAM, SAM and SOM two ways, top-down from a sourced base and bottom-up from
  customer counts x price, with a low-high range on every input, then triangulates: when the two
  methods disagree by more than 2x it says so. Flags missing or placeholder sources, a SAM bigger
  than the TAM and an aggressive SOM share. Supports USD and INR (lakh / crore). Use when the user
  says "how big is my market", "TAM SAM SOM", "size the market", "market slide", or an investor
  asks about market size.
argument-hint: "[init | size]"
---

# seed-market

Investors discount top-down numbers and trust bottom-up ones. This tool does both and makes
them check each other.

```bash
python3 "${CLAUDE_SKILL_DIR}/market.py" init            # seed/market.json from the example
python3 "${CLAUDE_SKILL_DIR}/market.py" size --write    # seed/market.md + seed/market-result.json
```

## Steps

1. `init`, then fill `seed/market.json` with the user. Research each input with web search and
   put the URL or report name in `source`. Never invent a number; when nothing reliable exists,
   say so and give a range instead.
2. Run `size --write` and fix every flag before showing the result.
3. Present TAM / SAM / SOM with ranges, the bottom-up arithmetic in one line per segment, and the
   sources.

## Rules

- Bottom-up SAM is the headline when both methods exist.
- SOM above 10% of SAM is flagged as aggressive; at seed, low single digits is credible.
- Keep units consistent: yearly spend, not monthly; households, not people, when pricing per home.
