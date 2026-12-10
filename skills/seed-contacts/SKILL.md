---
name: seed-contacts
description: >-
  Investor Contact Finder. Finds how to reach each investor from what they publish
  themselves: the pitch or application form a fund asks founders to use (Typeform, Tally,
  Airtable, Google Forms, an /apply page), email addresses on the firm's own site including
  "name [at] fund [dot] com" obfuscation, and the contact page, each with the URL it was found
  on. Enriches the seed-investors list with a contact route per investor. Never guesses
  addresses from name patterns, never reads LinkedIn, respects robots.txt and crawls only a
  handful of public pages per firm. Use when the user says "find investor emails", "how do I
  contact this fund", "get emails for my investor list", "where do I send my deck", or after
  seed-investors and before seed-outreach.
argument-hint: "[find SITE | enrich CSV | check EMAIL]"
---

# seed-contacts

The best way to reach an investor is the one they ask for. Many funds say "apply here" and
ignore cold email; others publish a pitch@ address. This skill finds that route and records
where it was published, so outreach goes where it is welcome.

```bash
python3 "${CLAUDE_SKILL_DIR}/contacts.py" find https://fund.example/
python3 "${CLAUDE_SKILL_DIR}/contacts.py" find --from-file saved-page.html --base https://fund.example/contact
python3 "${CLAUDE_SKILL_DIR}/contacts.py" enrich seed/investors.csv --out seed/investors-contacts.csv
python3 "${CLAUDE_SKILL_DIR}/contacts.py" check pitch@fund.example
```

## Steps

1. Start from the seed-investors CSV. Add a `website` column with each firm's own site when the
   `source_url` is a news article.
2. `enrich` the CSV. For every investor without an email it visits the firm's root, /contact,
   /about, /team, /apply, /pitch, /submit and /founders pages (one second apart, robots.txt
   respected) and picks the best route: a pitch form first, then a firm-domain email
   (pitch@, deals@, founders@ before hello@ and info@), then the contact page.
3. If the shell cannot reach the web, open the firm's contact page with web fetch, save the HTML
   and use `find --from-file ... --base URL`.
4. Show the user the route and the source for each investor. Mark investors with no published
   route as "warm intro needed".
5. Hand the enriched CSV to seed-outreach. Investors whose route is a form get a short pitch
   written for that form instead of an email.

## Rules

- Only addresses the firm or the person published. Never build addresses from name patterns
  (first.last@fund.com), never use breached or purchased lists, never read LinkedIn.
- A personal address found on a personal site is used only if the person invites pitches there.
- `check` confirms the syntax and that the domain resolves; it does not prove the mailbox exists.
- When a fund says "applications only" or "no cold email", respect it: use the form.
