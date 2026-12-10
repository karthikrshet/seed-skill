---
name: seed-investors
description: >-
  Investor Finder. Ranks investors by fit for the user's startup, 0-100, with every point
  explained: sector match, stage, check size, geography, recent activity, whether they lead, warm
  intro paths, and penalties for conflicts (backing a direct competitor) and unsourced facts. Also
  checks the list for duplicates, malformed emails and stale investors, and searches SEC EDGAR Form
  D filings for newly raised funds. Public sources only, never LinkedIn scraping, never behind a
  login. Use when the user says "who should I pitch", "find investors", "rank my investor list",
  "which VCs invest in X", or before seed-outreach.
argument-hint: "[rank CSV | check CSV | edgar QUERY]"
---

# seed-investors

```bash
python3 "${CLAUDE_SKILL_DIR}/investors.py" check investors.csv
python3 "${CLAUDE_SKILL_DIR}/investors.py" rank investors.csv --profile seed/profile.json --write --csv-out seed/investors.csv
SEC_USER_AGENT="Your Name you@example.com" python3 "${CLAUDE_SKILL_DIR}/investors.py" edgar "pre-seed fund" --since 2026-01-01
```

## Steps

1. Build `seed/profile.json` with the user (copy `profile.example.json`): sectors, stage, target
   check, locations, competitors, whether a lead is needed.
2. Research investors with web search from public pages: the firm's own site, press about their
   recent deals, accelerator demo-day pages, SEC Form D. Write one CSV row per person with the
   columns in `investors.example.csv` and the `source_url` for each.
3. `check` (exit 1 while issues remain), fix issues, then `rank --write` (saves `seed/investors.json` for seed-outreach).
4. Show the top 10-25 with tier, score and the reasons.

## Rules

- Every fact has a link. Unsourced rows are penalised and flagged.
- Never scrape LinkedIn or anything behind a login. Never guess an email address; leave it blank.
- The EDGAR search needs a real name and email in `SEC_USER_AGENT`, as the SEC requires.
