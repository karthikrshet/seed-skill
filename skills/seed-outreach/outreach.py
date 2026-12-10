#!/usr/bin/env python3
"""seed-outreach: investor outreach pipeline. Drafts, approvals, follow-ups, reply triage
and calendar invites. This script never sends anything: Claude sends approved drafts
through the user's own Gmail connector, one batch at a time, after an explicit yes.

    python3 outreach.py import seed/investors.json         # add ranked investors to the pipeline
    python3 outreach.py draft [--limit 20]                  # write first-touch drafts (status: drafted)
    python3 outreach.py approve BATCH_ID                    # the user said yes: mark the batch approved
    python3 outreach.py sent ID [--date 2026-12-10]         # record a send (Claude calls this after Gmail)
    python3 outreach.py due [--today 2026-12-14]            # follow-ups due (business days 3, 7, 14)
    python3 outreach.py reply ID reply.txt                  # classify a reply and update the thread
    python3 outreach.py invite ID "2026-12-17 10:00" [--tz Asia/Kolkata] [--minutes 30]
    python3 outreach.py status [--json]                     # the funnel
    python3 outreach.py export pipeline.csv                 # the pipeline as a spreadsheet

Guardrails (enforced here, not just promised)
  - Daily cap on first-touch emails (config daily_cap, default 20).
  - Every draft carries the sender's real name and an opt-out line; drafts without them are refused.
  - A "pass", an unsubscribe or a bounce closes the thread for good: no more drafts or follow-ups.
  - At most 2 follow-ups per investor.
  - Only drafts in an approved batch can be marked sent.

Pipeline lives in seed/outreach/pipeline.json. Config in seed/outreach/config.json:
  {"sender_name", "sender_email", "company", "one_liner", "traction", "raise", "deck_url", "daily_cap"}
Exit codes: 0 ok, 1 refused by a guardrail, 2 bad input.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import uuid

DIR = "seed/outreach"
PIPE = os.path.join(DIR, "pipeline.json")
CONF = os.path.join(DIR, "config.json")
FOLLOWUP_DAYS = [3, 7, 14]  # business days after the previous touch
MAX_FOLLOWUPS = 2
CLOSED = {"passed", "unsubscribed", "bounced"}
OPT_OUT = "If this isn't a fit, just reply \"no\" and I won't follow up again."

REPLY_RULES = [
    ("bounced", r"(delivery (has )?failed|undeliverable|address not found|mailer-daemon|does not exist)"),
    ("unsubscribed", r"\b(unsubscribe|remove me|stop emailing|do not contact|take me off)\b"),
    ("out_of_office", r"\b(out of (the )?office|on leave|on vacation|limited access to email|auto-?reply)\b"),
    ("meeting", r"\b(let'?s (chat|talk|meet|connect)|happy to (chat|meet|talk)|calendly|book a (time|slot)|"
                r"(mon|tue|wed|thu|fri)[a-z]*\b[^.]{0,30}\b(\d{1,2}(:\d\d)?\s*(am|pm)|works)|what times?|send (me )?(some )?times)"),
    ("passed", r"\b(not a fit|pass(ing)?( on this)?|not (for us|investing)|outside (our|my) (focus|thesis)|"
               r"no(t)? (the )?right (time|fit)|we('ll| will) sit this one out|not interested|decline)\b"),
    ("question", r"\?"),
    ("interested", r"\b(interested|intrigued|love to learn|tell me more|send (over )?(the )?deck|keep me posted)\b"),
]


def today_str():
    return dt.date.today().isoformat()


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path) as fh:
        return json.load(fh)


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def add_business_days(d, n):
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def classify(text):
    t = (text or "").lower()
    # strip quoted history so we classify only the new reply
    t = re.split(r"\n\s*(on .{0,80} wrote:|-----original message-----|from: )", t)[0]
    t = "\n".join(l for l in t.splitlines() if not l.strip().startswith(">"))
    for label, rx in REPLY_RULES:
        if re.search(rx, t):
            return label
    return "other"


def first_name(name):
    return (name or "there").split()[0]


def draft_email(inv, conf):
    hook = inv.get("hook") or ""
    if not hook and inv.get("why"):
        sector = next((w for w in inv["why"] if w.startswith("sector")), "")
        if sector:
            hook = "I saw %s backs %s companies, so this felt relevant." % (inv.get("firm"), sector.split(": ", 1)[-1])
    body = [
        "Hi %s," % first_name(inv.get("name")),
        "",
        (hook + " " if hook else "") + "I'm %s, building %s: %s." % (conf["sender_name"], conf["company"], conf["one_liner"]),
    ]
    if conf.get("traction"):
        body.append(conf["traction"])
    body.append("We're raising %s. Would you be open to a 20-minute call next week?" % conf.get("raise", "our seed round"))
    if conf.get("deck_url"):
        body.append("Deck: %s" % conf["deck_url"])
    body += ["", OPT_OUT, "", conf["sender_name"]]
    subject = "%s x %s: %s" % (conf["company"], inv.get("firm") or inv.get("name"), conf.get("subject_tail", "seed round"))
    return subject, "\n".join(body)


def followup_email(inv, conf, n):
    lines = {1: "Bumping this in case it got buried. Happy to send the deck or answer anything by email.",
             2: "Last note from me on this. If the timing is off, no worries at all."}
    body = ["Hi %s," % first_name(inv.get("name")), "", lines[n], "", OPT_OUT, "", conf["sender_name"]]
    return "Re: " + inv["thread"][0]["subject"], "\n".join(body)


def check_draft(body, conf):
    if conf["sender_name"] not in body:
        return "draft must carry the sender's real name"
    if OPT_OUT not in body:
        return "draft must carry the opt-out line"
    return None


def cmd_import(a, pipe):
    with open(a.file) as fh:
        ranked = json.load(fh)
    added = 0
    existing = {(i["name"], i["firm"]) for i in pipe["investors"].values()}
    for r in ranked:
        if (r.get("name"), r.get("firm")) in existing:
            continue
        if not r.get("email"):
            continue
        iid = "inv_" + uuid.uuid4().hex[:8]
        pipe["investors"][iid] = {"id": iid, "name": r["name"], "firm": r.get("firm"), "email": r["email"],
                                  "score": r.get("score"), "why": r.get("why", []), "status": "new",
                                  "thread": [], "followups": 0}
        added += 1
    print("imported %d investors (%d total)" % (added, len(pipe["investors"])))
    return 0


def cmd_draft(a, pipe, conf):
    cap = int(conf.get("daily_cap", 20))
    sent_today = sum(1 for i in pipe["investors"].values() for t in i["thread"]
                     if t["kind"] == "first" and t.get("sent") == (a.today or today_str()))
    room = max(0, min(a.limit, cap - sent_today))
    if room == 0:
        print("daily cap of %d first-touch emails reached" % cap)
        return 1
    batch = "batch_" + uuid.uuid4().hex[:6]
    n = 0
    for inv in sorted(pipe["investors"].values(), key=lambda x: -(x.get("score") or 0)):
        if n >= room:
            break
        if inv["status"] != "new":
            continue
        subject, body = draft_email(inv, conf)
        err = check_draft(body, conf)
        if err:
            print("refused: " + err)
            return 1
        inv["thread"].append({"kind": "first", "subject": subject, "body": body, "batch": batch,
                              "approved": False, "sent": None})
        inv["status"] = "drafted"
        n += 1
    pipe["batches"][batch] = {"created": a.today or today_str(), "count": n, "approved": False}
    print("drafted %d emails in %s. Show them to the user; nothing is sent until they approve %s." % (n, batch, batch))
    return 0


def cmd_approve(a, pipe):
    b = pipe["batches"].get(a.batch)
    if not b:
        print("no batch %s" % a.batch, file=sys.stderr)
        return 2
    b["approved"] = True
    for inv in pipe["investors"].values():
        for t in inv["thread"]:
            if t.get("batch") == a.batch:
                t["approved"] = True
    print("%s approved: %d emails may now be sent through Gmail" % (a.batch, b["count"]))
    return 0


def cmd_sent(a, pipe):
    inv = pipe["investors"].get(a.id)
    if not inv:
        return 2
    pending = [t for t in inv["thread"] if t.get("sent") is None and t["kind"] in ("first", "followup")]
    if not pending:
        print("nothing pending for %s" % a.id)
        return 1
    t = pending[0]
    if not t.get("approved"):
        print("refused: this draft is not in an approved batch")
        return 1
    if inv["status"] in CLOSED:
        print("refused: thread is closed (%s)" % inv["status"])
        return 1
    t["sent"] = a.date or today_str()
    inv["status"] = "contacted"
    inv["last_touch"] = t["sent"]
    print("recorded send to %s on %s" % (inv["name"], t["sent"]))
    return 0


def due_list(pipe, today):
    out = []
    for inv in pipe["investors"].values():
        if inv["status"] != "contacted" or inv["followups"] >= MAX_FOLLOWUPS or not inv.get("last_touch"):
            continue
        last = dt.date.fromisoformat(inv["last_touch"])
        due = add_business_days(last, FOLLOWUP_DAYS[inv["followups"]])
        if today >= due:
            out.append((inv, due))
    return out


def cmd_due(a, pipe, conf):
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    items = due_list(pipe, today)
    if not items:
        print("no follow-ups due")
        return 0
    batch = "batch_" + uuid.uuid4().hex[:6]
    for inv, due in items:
        n = inv["followups"] + 1
        subject, body = followup_email(inv, conf, n)
        inv["thread"].append({"kind": "followup", "n": n, "subject": subject, "body": body,
                              "batch": batch, "approved": False, "sent": None})
        inv["followups"] = n
        print("follow-up %d for %s (%s), due %s" % (n, inv["name"], inv["firm"], due))
    pipe["batches"][batch] = {"created": today.isoformat(), "count": len(items), "approved": False}
    print("drafted in %s; approve it before anything is sent" % batch)
    return 0


def cmd_reply(a, pipe):
    inv = pipe["investors"].get(a.id)
    if not inv:
        return 2
    with open(a.file) as fh:
        text = fh.read()
    label = classify(text)
    inv["thread"].append({"kind": "reply", "label": label, "body": text[:2000], "received": today_str()})
    new_status = {"bounced": "bounced", "unsubscribed": "unsubscribed", "passed": "passed",
                  "meeting": "meeting", "interested": "engaged", "question": "engaged"}.get(label)
    if new_status and inv["status"] not in CLOSED:
        inv["status"] = new_status
    print("%s: %s -> status %s" % (inv["name"], label, inv["status"]))
    if label == "question":
        print("answer from the plan/model numbers; never invent a figure")
    return 0


def ics_escape(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def make_ics(summary, start, minutes, tz, organizer, attendee, description=""):
    end = start + dt.timedelta(minutes=minutes)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    uid = uuid.uuid4().hex + "@seed-skill"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//seed-skill//outreach//EN", "METHOD:REQUEST",
             "BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + stamp,
             "DTSTART;TZID=%s:%s" % (tz, start.strftime("%Y%m%dT%H%M%S")),
             "DTEND;TZID=%s:%s" % (tz, end.strftime("%Y%m%dT%H%M%S")),
             "SUMMARY:" + ics_escape(summary), "DESCRIPTION:" + ics_escape(description),
             "ORGANIZER:mailto:" + organizer, "ATTENDEE;RSVP=TRUE:mailto:" + attendee,
             "END:VEVENT", "END:VCALENDAR"]
    folded = []
    for l in lines:  # RFC 5545: lines over 75 octets are folded
        while len(l.encode()) > 75:
            folded.append(l[:74])
            l = " " + l[74:]
        folded.append(l)
    return "\r\n".join(folded) + "\r\n"


def cmd_invite(a, pipe, conf):
    inv = pipe["investors"].get(a.id)
    if not inv:
        return 2
    start = dt.datetime.strptime(a.when, "%Y-%m-%d %H:%M")
    summary = "%s x %s" % (conf["company"], inv.get("firm") or inv["name"])
    ics = make_ics(summary, start, a.minutes, a.tz, conf["sender_email"], inv["email"],
                   "Intro call. Deck: %s" % conf.get("deck_url", ""))
    path = os.path.join(DIR, "invite-%s.ics" % inv["id"])
    with open(path, "w", newline="") as fh:
        fh.write(ics)
    inv["status"] = "meeting"
    inv["meeting"] = {"start": a.when, "tz": a.tz, "minutes": a.minutes}
    print("wrote %s: %s, %s %s (%d min)" % (path, summary, a.when, a.tz, a.minutes))
    return 0


def funnel(pipe):
    from collections import Counter
    c = Counter(i["status"] for i in pipe["investors"].values())
    contacted = sum(v for k, v in c.items() if k not in ("new", "drafted"))
    replied = sum(c.get(s, 0) for s in ("engaged", "meeting", "passed", "unsubscribed"))
    return {"total": len(pipe["investors"]), "by_status": dict(c), "contacted": contacted,
            "reply_rate": round(replied / contacted, 3) if contacted else None,
            "meeting_rate": round(c.get("meeting", 0) / contacted, 3) if contacted else None}


def cmd_status(pipe, as_json=False):
    if as_json:
        print(json.dumps(funnel(pipe), indent=2))
        return 0
    from collections import Counter
    c = Counter(i["status"] for i in pipe["investors"].values())
    total = len(pipe["investors"])
    order = ["new", "drafted", "contacted", "engaged", "meeting", "passed", "unsubscribed", "bounced"]
    for s in order:
        if c.get(s):
            print("  %-13s %3d" % (s, c[s]))
    contacted = sum(c.get(s, 0) for s in order[2:])
    replied = sum(c.get(s, 0) for s in ("engaged", "meeting", "passed", "unsubscribed"))
    if contacted:
        print("  reply rate %.0f%%, meeting rate %.0f%% of %d contacted" % (100 * replied / contacted, 100 * c.get("meeting", 0) / contacted, contacted))
    print("  %d investors in the pipeline" % total)
    return 0


def cmd_export(a, pipe):
    import csv
    with open(a.file, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "name", "firm", "email", "score", "status", "followups", "last_touch", "last_reply", "meeting"])
        for i in sorted(pipe["investors"].values(), key=lambda x: -(x.get("score") or 0)):
            replies = [t for t in i["thread"] if t["kind"] == "reply"]
            m = i.get("meeting") or {}
            w.writerow([i["id"], i["name"], i.get("firm"), i["email"], i.get("score"), i["status"], i["followups"],
                        i.get("last_touch", ""), replies[-1]["label"] if replies else "",
                        ("%s %s" % (m.get("start", ""), m.get("tz", ""))).strip()])
    print("wrote %s (%d investors)" % (a.file, len(pipe["investors"])))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Investor outreach pipeline (drafts only, never sends)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    specs = {
        "import": [("file", {})],
        "draft": [("--limit", {"type": int, "default": 20}), ("--today", {})],
        "approve": [("batch", {})],
        "sent": [("id", {}), ("--date", {})],
        "due": [("--today", {})],
        "reply": [("id", {}), ("file", {})],
        "invite": [("id", {}), ("when", {}), ("--tz", {"default": "Asia/Kolkata"}),
                   ("--minutes", {"type": int, "default": 30})],
        "status": [("--json", {"action": "store_true"})],
        "classify": [("file", {})],
        "export": [("file", {})],
    }
    for name, args in specs.items():
        p = sub.add_parser(name)
        for flag, kw in args:
            p.add_argument(flag, **kw)
    a = ap.parse_args(argv)
    if a.cmd == "classify":
        with open(a.file) as fh:
            print(classify(fh.read()))
        return 0
    pipe = load(PIPE, {"investors": {}, "batches": {}})
    conf = load(CONF, None)
    if a.cmd in ("draft", "due", "invite") and not conf:
        print("error: create %s first (sender_name, sender_email, company, one_liner)" % CONF, file=sys.stderr)
        return 2
    handlers = {
        "import": lambda: cmd_import(a, pipe), "draft": lambda: cmd_draft(a, pipe, conf),
        "approve": lambda: cmd_approve(a, pipe), "sent": lambda: cmd_sent(a, pipe),
        "due": lambda: cmd_due(a, pipe, conf), "reply": lambda: cmd_reply(a, pipe),
        "invite": lambda: cmd_invite(a, pipe, conf), "status": lambda: cmd_status(pipe, a.json),
        "export": lambda: cmd_export(a, pipe),
    }
    try:
        code = handlers[a.cmd]()
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if a.cmd not in ("status", "export"):
        save(PIPE, pipe)
    return code or 0


if __name__ == "__main__":
    sys.exit(main())
