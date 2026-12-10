---
name: seed-outreach
description: >-
  The Closer. Runs investor outreach end to end without ever sending on its own: imports the
  ranked investor list, drafts a personalised first email per investor, waits for the user to
  approve each batch, records sends made through the user's Gmail connector, schedules follow-ups
  on business days 3 and 7 (at most two), classifies replies (meeting, interested, question, pass,
  unsubscribe, bounce, out of office), closes a thread for good on a no, and writes RFC 5545
  calendar invites for booked calls. Enforces a daily cap, the sender's real name and an opt-out
  line in code. Use when the user says "email investors", "do outreach", "follow up with
  everyone", "who replied", "book the call", or after seed-investors.
argument-hint: "[import | draft | approve | sent | due | reply | invite | status]"
---

# seed-outreach

**Nothing is sent without the user's explicit yes, batch by batch.** The script only drafts and
keeps records. Claude sends approved drafts through the user's own Gmail connector, whose send
tool should be set to "Needs approval" so every send also shows an Allow / Deny card.

```bash
python3 "${CLAUDE_SKILL_DIR}/outreach.py" import seed/investors.json
python3 "${CLAUDE_SKILL_DIR}/outreach.py" draft --limit 10
python3 "${CLAUDE_SKILL_DIR}/outreach.py" approve batch_ab12cd        # only after the user says yes
python3 "${CLAUDE_SKILL_DIR}/outreach.py" sent inv_1234abcd           # after Gmail confirms the send
python3 "${CLAUDE_SKILL_DIR}/outreach.py" due                         # follow-ups due today
python3 "${CLAUDE_SKILL_DIR}/outreach.py" reply inv_1234abcd reply.txt
python3 "${CLAUDE_SKILL_DIR}/outreach.py" invite inv_1234abcd "2026-12-17 10:00" --tz Asia/Kolkata
python3 "${CLAUDE_SKILL_DIR}/outreach.py" status [--json]
python3 "${CLAUDE_SKILL_DIR}/outreach.py" export seed/outreach/pipeline.csv     # for a spreadsheet
```

## Steps

1. Create `seed/outreach/config.json`: sender_name (real name), sender_email, company, one_liner,
   traction, raise, deck_url, daily_cap.
2. `import`, then `draft`. Read each draft; improve the first line with one specific, sourced
   fact about the investor. Show the whole batch to the user.
3. Only when the user approves: `approve BATCH`, send each draft with Gmail, then `sent ID`.
4. Each day: check Gmail for replies, save each reply to a file, run `reply`. Answer questions only
   with numbers from `seed/plan.md` or `seed/model.json`. On a meeting: propose times, then
   `invite` and create the event with the Calendar connector (or attach the .ics).
5. `due` drafts follow-ups into a new batch, which also needs approval.

## Hard rules

- A pass, an unsubscribe or a bounce closes the thread. Never contact that person again.
- At most 2 follow-ups. Daily cap on first emails (default 20).
- No invented traction, no fake urgency, no "following up on our call" when there was no call.
