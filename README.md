# Seed Skill

**Twelve Claude skills that take a startup from idea to funded.** Competitor research, market
sizing, a 36-month model with scenarios, the business plan, the pitch deck, investor ranking,
approval-gated outreach, pitch coaching, term sheet and cap table math, the data room, monthly
investor updates and a YC application reviewer. Built for founders in the US and India.

[![CI](https://github.com/karthikrshet/seed-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/karthikrshet/seed-skill/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/live%20demo-online-7dd3a8)](https://karthikrshet.github.io/seed-skill/)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue)](#install)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)](#install)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

**Live demo: [karthikrshet.github.io/seed-skill](https://karthikrshet.github.io/seed-skill/)**:
the model, the SAFE and priced-round calculator, the exit waterfall and the market sizer, running
in your browser with the same math as the Python tools.

![The 36-month model in the live demo](docs/assets/demo-model.png)

Free, MIT, no signup, no API key, nothing to `pip install`. The tools are plain Python standard
library: they read free public data (Apple's App Store feeds, SEC EDGAR) and do the arithmetic.
Everything lands in a `seed/` folder in your project, so each skill picks up where the last one
stopped.

---

## Contents

- [Install](#install)
- [The twelve skills](#the-twelve-skills)
- [How they fit together](#how-they-fit-together)
- [Quick start](#quick-start)
- [Why the numbers are trustworthy](#why-the-numbers-are-trustworthy)
- [India support](#india-support)
- [Safety: nothing sends without your yes](#safety-nothing-sends-without-your-yes)
- [Worked example](#worked-example)
- [Development](#development)
- [FAQ](#faq)
- [Fine print](#fine-print)

## Install

**In Claude (web, desktop or mobile):** paste this into a chat.

```
https://github.com/karthikrshet/seed-skill

install skill
```

**As a Claude Code plugin:**

```
/plugin marketplace add karthikrshet/seed-skill
/plugin install seed-skill@seed-skill
```

Plugin skills are namespaced (`/seed-skill:seed-model`). For the short names, copy the folders:

```bash
git clone https://github.com/karthikrshet/seed-skill.git
cp -r seed-skill/skills/seed-* ~/.claude/skills/          # global
cp -r seed-skill/skills/seed-* your-repo/.claude/skills/  # or per project
```

No Claude Code? Paste any single `SKILL.md` at the top of a chat; the method still works without
the scripts.

Requirements: Python 3.8+. The SEC search needs your name and email in `SEC_USER_AGENT`, as the
SEC requires. To send email and book calls, connect Gmail and Google Calendar in Claude and set
their send tools to **Needs approval**.

## The twelve skills

| command | job | what it does |
| --- | --- | --- |
| `/seed-scout` | Competitor Scout | Reads up to 500 recent App Store reviews per competitor, tags every 1-2 star review by complaint theme, ranks themes by a 95% Wilson confidence interval and shows whether each is rising or falling. |
| `/seed-market` | Market Sizer | TAM / SAM / SOM top-down and bottom-up, a low-high range on every input, a source on every number, and a triangulation check when the two methods disagree. |
| `/seed-model` | Financial Modeler | 36 months for SaaS or marketplaces: churn, hiring plan, staged raises, runway, break-even, "default alive", LTV, CAC payback, burn multiple. Bear / base / bull scenarios and a sensitivity tornado. |
| `/seed-plan` | Business Planner | The nine-section plan from your own words, cross-checked: the raise matches the model, use of funds adds up, year-3 revenue fits inside the SOM, traction claims match your metrics. |
| `/seed-deck` | Pitch Deck Designer | A 12-slide, self-contained HTML deck (no external fonts or scripts) that presents full-screen and prints one slide per page to PDF. Lints word count and missing numbers. |
| `/seed-investors` | Investor Finder | Ranks investors 0-100 with every point explained (sector, stage, check size, geography, recent activity, lead, warm intro) and penalties for conflicts and unsourced facts. SEC Form D search for new funds. |
| `/seed-outreach` | The Closer | Personalised drafts, batch approval, recorded sends, business-day follow-ups, reply triage, RFC 5545 calendar invites. Guardrails enforced in code. |
| `/seed-coach` | Pitch Coach | 46 hard questions plus questions generated from your own weak spots, a 10-point answer rubric and a call prep sheet. |
| `/seed-terms` | Term Sheet Reader | Post- and pre-money SAFEs, priced rounds with the option-pool shuffle solved exactly, exit waterfalls with preferences and participation caps, and a 20-rule term sheet scanner. |
| `/seed-dataroom` | Data Room Builder | Folder structure and checklist for the US or India, seed or Series A, a weighted completeness score, stale financials and leaked secrets flagged. |
| `/seed-updates` | Investor Updates | The monthly update: KPIs vs last month and vs goal, burn, 3-month average burn, runway, and an honesty check for lowlights and asks. |
| `/seed-yc` | YC Application Reviewer | Scores a YC-style application answer by answer: the 50-character one-liner, length, specificity, buzzwords, hedging, traction time frames. |

Say what you want in plain words ("find my competitors' weak points", "how much do I own after
this round", "follow up with everyone who hasn't replied") and Claude picks the skill.

## How they fit together

```
scout ──► market ──► model ──► plan ──► deck              the story and the numbers
                                │
investors ──► outreach ──► coach                          the raise
                                │
                     terms ──► dataroom                   when an investor says yes
                                │
                             updates                      every month, before and after
yc                                                         when you apply to an accelerator
```

Each tool writes to `seed/` and reads what the others wrote: the plan quotes the model, the deck
quotes the plan, the coach asks about the weak spots the model and the market found.

## Quick start

```bash
mkdir my-startup && cd my-startup
S=path/to/seed-skill/skills

python3 $S/seed-model/model.py init          # edit seed/assumptions.json
python3 $S/seed-model/model.py run --write
python3 $S/seed-model/model.py scenarios

python3 $S/seed-terms/terms.py round --pre 8m --raise 2m --pool 10 --shares 9m --safe Angel=500k@10m:20
```

```
Priced round: $8,000,000 pre-money, $2,000,000 raised, $10,000,000 post
  price per share     0.708333
  pool top-up         1,411,764 shares (paid for by existing holders)
  effective pre-money $6,375,000 (headline pre minus the pool top-up and SAFE conversions)

  holder                                   shares    post %
  Common + granted options              9,000,000    63.75%
  Pool top-up (pre-money)               1,411,764    10.00%
  Angel (SAFE)                            882,352     6.25%
  New investors                         2,823,529    20.00%
```

In Claude you do not need the commands: ask, and the skill runs them.

Handy flags for scripting: `--json` on terms, plan, coach and outreach status; exit-code gates
with `investors check`, `plan check`, `dataroom check --min-score` and `yc review --min-score`;
CSV exports with `investors rank --csv-out` and `outreach export`. Run `make all` to lint, test and
rebuild the example.

## Why the numbers are trustworthy

Most "AI pitch tools" produce confident-looking numbers nobody can trace. These tools are built
the other way round:

- **Exact arithmetic.** Cap table math uses Python fractions; shares are floored once, at the end.
  A priced round with converting SAFEs is a coupled system (the SAFE price depends on the round
  price, which depends on the SAFE shares and the pool top-up); it is solved as one fixed point,
  not approximated in steps.
- **Honest statistics.** Review themes come with 95% Wilson intervals and are ranked by the lower
  bound, so a theme seen in 2 reviews cannot outrank one seen in 80. Small samples are labelled
  directional.
- **Cross-checks, not vibes.** Top-down vs bottom-up market sizes, model vs plan vs metrics, use of
  funds vs the raise: every mismatch is reported with both numbers.
- **Every fact has a source.** Market inputs and investor rows carry a URL; placeholders and
  unsourced rows are flagged and penalised.
- **Word-boundary matching everywhere.** "fee" does not match "feedback", "pan" does not match
  "company". Small things, but they are what make keyword tools wrong.
- **Deterministic.** The same inputs give the same outputs, to the cent, on every machine.
- **Tested.** 100+ unit tests, run in CI on Python 3.10-3.13 (Linux) plus macOS and Windows, including the cases
  that usually break: a pool already big enough, an exit below the preference, a participation cap,
  quoted email history, RFC 5545 line folding, raises that are not negative burn.

## India support

Pass `--region in` or set `"currency": "INR"` and the tools speak rupees: amounts like `50l`,
`2cr` or `50 lakh` are understood and printed as `₹1,23,45,678`.

- **seed-terms** flags FEMA pricing for non-resident investors (FC-GPR, valuation report) and CCPS
  conversion terms, and notes how Indian SAFEs (iSAFE, CCPS) are usually structured.
- **seed-dataroom** has an India checklist: MOA and AOA, DPIIT recognition, PAN / TAN / GST,
  register of members, FC-GPR filings.
- **seed-coach** asks about Indian regulation where relevant (FSSAI, RBI, DPDP Act).
- **seed-outreach** defaults calendar invites to `Asia/Kolkata`.

## Safety: nothing sends without your yes

`seed-outreach` never sends anything. It drafts, and it keeps records. Claude sends approved
drafts through your own Gmail connector, one approved batch at a time. The guardrails live in
code, not only in instructions:

- A draft without your real name or the opt-out line is refused.
- A draft cannot be marked sent unless its batch was approved.
- A pass, an unsubscribe or a bounce closes the thread for good.
- At most two follow-ups, on business days 3 and 7. Daily cap on first emails (default 20).

The investor finder reads public sources only. It never logs in anywhere, never scrapes
LinkedIn, and never guesses email addresses.

## Worked example

[`examples/tiffinly`](examples/tiffinly) is a complete run for a fictional meal-subscription
startup raising $1M: competitor report, market sizing, model, scenarios, sensitivity, plan,
deck, round, waterfall, term sheet scan, investor update and YC review. Regenerate it with
`bash examples/tiffinly/run.sh`.

| Pitch deck (generated) | Cap table (live demo) |
| --- | --- |
| ![Market slide](docs/assets/deck-market-slide.png) | ![Priced round](docs/assets/demo-round.png) |

## Development

```bash
python3 -m unittest discover -s tests -t . -v   # no dependencies
pip install ruff && ruff check .                 # lint
bash examples/tiffinly/run.sh                    # regenerate the example
```

Repository layout:

```
skills/seed-*/SKILL.md     what Claude reads: when to use the skill and how
skills/seed-*/*.py         the tool, standard library only, one file per skill
skills/seed-*/*.example.*  example inputs
tests/                     unit tests and fixtures (synthetic data only)
docs/                      the live demo (GitHub Pages)
examples/tiffinly/         a full worked example
.claude-plugin/            Claude Code plugin and marketplace manifests
```

Each skill folder is self-contained, so you can copy just one. See
[CONTRIBUTING.md](CONTRIBUTING.md) to add a rule, a question or a skill.

## FAQ

**Does it send emails on its own?** No. The outreach tool only drafts and keeps records; Claude
sends an approved batch through your Gmail connector, and each send can also ask you to confirm.

**Do I need Claude Code?** No. It works in Claude on the web, desktop and mobile. Claude Code adds
the plugin install and runs the scripts locally.

**Where does my data go?** Into a `seed/` folder in your own project. The tools only call Apple's
public App Store endpoints and SEC EDGAR, and only when you ask.

**Is the term sheet reader a lawyer?** No. It does exact arithmetic and flags known traps. A
startup lawyer reads every document before you sign.

**Can I use it in rupees?** Yes: `--region in` or `"currency": "INR"`, with lakh and crore input
and output, and India-specific checks. See [India support](#india-support).

## Roadmap

- Google Play reviews in `seed-scout`, alongside the App Store.
- A priced-round mode in `seed-terms` that reads the cap table straight from a Carta or
  spreadsheet export.
- Cohort retention curves in `seed-model` from real monthly cohorts.
- More regions for `seed-dataroom` (UK, Singapore).

Ideas and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Fine print

**No promise of funding.** This is software that drafts, researches and does arithmetic.
Investors decide, based on your business.

**Not legal, tax or investment advice.** `seed-terms` explains common clauses and does the math.
Have a startup lawyer read anything before you sign it.

**Projections are not forecasts.** The model is your assumptions, made consistent.

**Example data is fictional.** The companies, investors and reviews in the examples and tests are
made up.

## Acknowledgements

Inspired by [Jakeschincariol/seed-skill](https://github.com/Jakeschincariol/seed-skill) (MIT).
This is an independent implementation with a different design: new scenario and sensitivity
modelling, confidence intervals, exit waterfalls, pre-money SAFEs, India support, the YC reviewer
and a browser demo.

## License

[MIT](LICENSE) © 2026 Karthik Rajesh Shet
