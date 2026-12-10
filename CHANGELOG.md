# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.2.0] - 2026-12-10

### Added
- seed-contacts, the 13th skill: finds each investor's published pitch form, email or contact
  page from the firm's own site, with the source URL, and enriches the investor CSV. Respects
  robots.txt and never guesses addresses from name patterns.

## [1.1.0] - 2026-12-10

### Added
- `--json` for `terms.py safe` and `waterfall`, `plan.py check`, `coach.py grade`, `outreach.py status`.
- Exit-code gates: `investors.py check`, `dataroom.py check --min-score`, `yc.py review --min-score`.
- CSV exports: `investors.py rank --csv-out`, `outreach.py export`.
- `coach.py drill --difficulty`, `scout.py analyze --top`, `deck.py themes`, `update.py --plain`.
- Indian digit grouping in the model for INR, a progress bar in the deck.
- Demo: Open Graph tags, favicon, mobile layout, keyboard focus styles, deep links to tabs.
- Makefile, .editorconfig, .gitattributes, CITATION.cff, Dependabot, code of conduct.

### Fixed
- `scout.py` validates the store country code before making a request.

## [1.0.0] - 2026-12-10

### Added
- Twelve skills: seed-scout, seed-market, seed-model, seed-plan, seed-deck, seed-investors,
  seed-outreach, seed-coach, seed-terms, seed-dataroom, seed-updates, seed-yc.
- Exact SAFE and priced-round math with the option-pool shuffle, pre- and post-money SAFEs.
- Exit waterfall with seniority, preference multiples, participation and caps.
- Bear / base / bull scenarios and a sensitivity tornado in the model.
- Wilson confidence intervals and trend detection in the competitor scout.
- India support: INR formatting and parsing (lakh, crore), FEMA and CCPS rules, India data room.
- Approval-gated outreach with guardrails enforced in code and RFC 5545 calendar invites.
- Live browser demo on GitHub Pages.
- Worked example (Tiffinly), CI on Python 3.10-3.13 across Linux, macOS and Windows.
