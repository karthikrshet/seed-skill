#!/usr/bin/env python3
"""seed-contacts: find how to reach an investor, from what they publish themselves.

    python3 contacts.py find https://fund.example/ [--json]             # crawl a firm's public pages
    python3 contacts.py find --from-file page.html --base https://fund.example/   # offline / saved page
    python3 contacts.py enrich seed/investors.csv [--out seed/investors-contacts.csv]
    python3 contacts.py check partner@fund.example                      # syntax + domain resolves

What it finds, in order of preference
  1. a pitch / application form the firm asks founders to use (Typeform, Tally, Airtable,
     Google Forms, or a /apply, /pitch, /submit page on the firm's site)
  2. an email address published on the firm's own pages (mailto links and plain text,
     including "name [at] fund [dot] com" style obfuscation)
  3. the firm's contact page

What it will not do
  - guess addresses from name patterns (first.last@...): guessed emails bounce, hurt your
    sender reputation, and are not consent to be contacted
  - read LinkedIn, log in anywhere, or ignore robots.txt
  - crawl more than a handful of pages per firm (root, /contact, /about, /team, /apply, /pitch)

Every result carries the URL it was found on. Exit codes: 0 ok, 2 bad input, 4 network error.
"""

import argparse
import csv
import html
import json
import os
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser

UA = "seed-skill-contacts/1.0 (+https://github.com/karthikrshet/seed-skill)"
PATHS = ["", "contact", "contact-us", "about", "team", "apply", "pitch", "submit", "founders"]
FORM_HOSTS = ("typeform.com", "tally.so", "airtable.com", "forms.gle", "docs.google.com/forms",
              "jotform.com", "hsforms.com", "fillout.com", "notion.site")
FORM_WORDS = re.compile(r"\b(apply|pitch|submit|application|send us your deck|founders? form|website form|seek funding|get funding)\b", re.I)
EMAIL_RX = re.compile(r"(?<![\w.+-])([a-z0-9][a-z0-9._%+-]{0,63})@([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,24})(?![\w-])", re.I)
OBFUSCATED = re.compile(r"([a-z0-9._%+-]+)\s*[\[\(\{]\s*at\s*[\]\)\}]\s*([a-z0-9-]+(?:\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*[a-z0-9-]+)+)", re.I)
JUNK_LOCAL = re.compile(r"^(noreply|no-reply|donotreply|example|test|user|name|email|you|your|sentry|wix|privacy|abuse|postmaster)$", re.I)
JUNK_DOMAIN = re.compile(r"(\.(png|jpe?g|gif|svg|webp|css|js)$|^(example\.(com|org)|domain\.com|sentry\.io|wixpress\.com))", re.I)
ROLE_RANK = {"pitch": 0, "deals": 0, "dealflow": 0, "founders": 0, "submit": 0, "apply": 0, "invest": 1,
             "investments": 1, "hello": 2, "hi": 2, "contact": 2, "info": 3, "team": 3}


class LinkParser:
    """Minimal href / text extraction without third-party HTML parsers."""

    A_RX = re.compile(r"<a\b[^>]*?href\s*=\s*([\"'])(.*?)\1[^>]*>(.*?)</a>", re.I | re.S)
    IFRAME_RX = re.compile(r"<iframe\b[^>]*?src\s*=\s*([\"'])(.*?)\1", re.I | re.S)
    TAG_RX = re.compile(r"<[^>]+>")

    @classmethod
    def links(cls, page):
        for m in cls.A_RX.finditer(page):
            yield html.unescape(m.group(2)).strip(), html.unescape(cls.TAG_RX.sub(" ", m.group(3))).strip()
        for m in cls.IFRAME_RX.finditer(page):
            yield html.unescape(m.group(2)).strip(), "embedded form"

    @classmethod
    def text(cls, page):
        page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.I | re.S)
        return html.unescape(cls.TAG_RX.sub(" ", page))


def registrable(host):
    parts = (host or "").lower().split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net", "ac", "gov") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def clean_email(local, domain):
    local, domain = local.strip(".").lower(), domain.strip(".").lower()
    if JUNK_LOCAL.match(local) or JUNK_DOMAIN.search(domain) or JUNK_DOMAIN.search(local + "@" + domain):
        return None
    if re.search(r"\d{3,}x\d|@\dx", local + "@" + domain):  # image@2x.png style false positives
        return None
    return local + "@" + domain


def extract(page, base_url):
    """Return {"emails": [...], "forms": [...], "contact_pages": [...]} found on one page."""
    host = urllib.parse.urlparse(base_url).netloc
    emails, forms, contacts = {}, {}, {}
    for href, label in LinkParser.links(page):
        if href.lower().startswith("mailto:"):
            addr = urllib.parse.unquote(href[7:].split("?")[0])
            m = EMAIL_RX.fullmatch(addr.strip())
            if m:
                e = clean_email(m.group(1), m.group(2))
                if e:
                    emails[e] = base_url
            continue
        url = urllib.parse.urljoin(base_url, href)
        low = url.lower()
        parsed = urllib.parse.urlparse(url)
        same_site = registrable(parsed.netloc) == registrable(host)  # go.fund.com counts as fund.com
        path_words = re.sub(r"([a-z])([A-Z])", r"\1 \2", parsed.path).replace("-", " ").replace("/", " ")
        if any(h in low for h in FORM_HOSTS) or (same_site and FORM_WORDS.search(label + " " + path_words)):
            forms[url] = label or "form"
        elif same_site and re.search(r"/contact", low):
            contacts[url] = label or "contact"
    text = LinkParser.text(page)
    for m in EMAIL_RX.finditer(text):
        e = clean_email(m.group(1), m.group(2))
        if e:
            emails.setdefault(e, base_url)
    for m in OBFUSCATED.finditer(text):
        domain = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", m.group(2))
        e = clean_email(m.group(1), domain)
        if e:
            emails.setdefault(e, base_url)
    return {"emails": [{"email": k, "source": v} for k, v in emails.items()],
            "forms": [{"url": k, "label": v[:60], "source": base_url} for k, v in forms.items()],
            "contact_pages": [{"url": k, "source": base_url} for k in contacts]}


def rank_emails(emails, site_host=None):
    """Firm-domain role addresses for pitching first, then other firm addresses, then the rest."""
    site = registrable(site_host) if site_host else None

    def key(e):
        local, domain = e["email"].split("@")
        on_site = 0 if site and registrable(domain) == site else 1
        return (on_site, ROLE_RANK.get(local, 5), e["email"])
    return sorted(emails, key=key)


def merge(results):
    out = {"emails": {}, "forms": {}, "contact_pages": {}}
    for r in results:
        for e in r["emails"]:
            out["emails"].setdefault(e["email"], e)
        for f in r["forms"]:
            out["forms"].setdefault(f["url"], f)
        for c in r["contact_pages"]:
            out["contact_pages"].setdefault(c["url"], c)
    return {k: list(v.values()) for k, v in out.items()}


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype and "text" not in ctype:
            return ""
        return r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def allowed(url):
    parts = urllib.parse.urlparse(url)
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url("%s://%s/robots.txt" % (parts.scheme, parts.netloc))
    try:
        rp.read()
    except OSError:
        return True  # no robots.txt reachable: the site has not opted out
    return rp.can_fetch(UA, url)


def crawl(site, delay=1.0, fetcher=fetch, robots=allowed):
    parts = urllib.parse.urlparse(site if "://" in site else "https://" + site)
    root = "%s://%s/" % (parts.scheme or "https", parts.netloc)
    results, visited, errors = [], [], []
    for p in PATHS:
        url = urllib.parse.urljoin(root, p)
        if url in visited:
            continue
        if not robots(url):
            errors.append("%s: blocked by robots.txt, skipped" % url)
            continue
        try:
            page = fetcher(url)
        except OSError as exc:
            if p == "":
                errors.append("%s: %s" % (url, exc))
            continue
        visited.append(url)
        if page:
            results.append(extract(page, url))
        time.sleep(delay)
    found = merge(results)
    found["emails"] = rank_emails(found["emails"], parts.netloc)
    found["visited"], found["errors"] = visited, errors
    return found


def best_route(found):
    if found["forms"]:
        f = found["forms"][0]
        return "form", f["url"], f["source"]
    if found["emails"]:
        e = found["emails"][0]
        return "email", e["email"], e["source"]
    if found["contact_pages"]:
        c = found["contact_pages"][0]
        return "contact page", c["url"], c["source"]
    return "", "", ""


def check_email(addr):
    m = EMAIL_RX.fullmatch(addr.strip())
    if not m:
        return {"email": addr, "valid_syntax": False, "domain_resolves": False}
    try:
        socket.getaddrinfo(m.group(2), None)
        resolves = True
    except OSError:
        resolves = False
    return {"email": addr, "valid_syntax": True, "domain_resolves": resolves,
            "note": "A resolving domain is not proof the mailbox exists. Prefer addresses the firm publishes."}


def enrich(rows, crawl_fn=crawl):
    for r in rows:
        r.setdefault("contact_route", "")
        r.setdefault("contact", "")
        r.setdefault("contact_source", "")
        if r.get("email"):
            r["contact_route"], r["contact"] = "email", r["email"]
            continue
        site = r.get("website") or r.get("source_url") or ""
        if not site.startswith("http"):
            continue
        found = crawl_fn(site)
        route, value, src = best_route(found)
        r["contact_route"], r["contact"], r["contact_source"] = route, value, src
        if route == "email":
            r["email"] = value
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find published investor contact routes")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("site", nargs="?")
    f.add_argument("--from-file")
    f.add_argument("--base", help="the URL a saved page came from")
    f.add_argument("--json", action="store_true")
    e = sub.add_parser("enrich")
    e.add_argument("csv")
    e.add_argument("--out")
    c = sub.add_parser("check")
    c.add_argument("email")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            print(json.dumps(check_email(a.email), indent=2))
            return 0
        if a.cmd == "find":
            if a.from_file:
                if not a.base:
                    print("error: --base URL is required with --from-file", file=sys.stderr)
                    return 2
                with open(a.from_file, encoding="utf-8", errors="replace") as fh:
                    found = merge([extract(fh.read(), a.base)])
                found["emails"] = rank_emails(found["emails"], urllib.parse.urlparse(a.base).netloc)
            elif a.site:
                found = crawl(a.site)
            else:
                print("error: give a site URL or --from-file", file=sys.stderr)
                return 2
            if a.json:
                print(json.dumps(found, indent=2))
                return 0
            route, value, src = best_route(found)
            print("best route: %s %s" % (route or "none found", value))
            if src:
                print("  found on %s" % src)
            for e2 in found["emails"]:
                print("  email  %-40s %s" % (e2["email"], e2["source"]))
            for fm in found["forms"]:
                print("  form   %-40s %s" % (fm["url"][:40], fm["label"]))
            for cp in found["contact_pages"]:
                print("  page   %s" % cp["url"])
            for err in found.get("errors", []):
                print("  ! " + err)
            return 0
        with open(a.csv, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        rows = enrich(rows)
        out = a.out or os.path.splitext(a.csv)[0] + "-contacts.csv"
        fields = list(rows[0].keys()) if rows else []
        with open(out, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        n = sum(1 for r in rows if r.get("contact_route"))
        print("wrote %s: a contact route for %d of %d investors" % (out, n, len(rows)))
    except FileNotFoundError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("network error: %s" % exc, file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
