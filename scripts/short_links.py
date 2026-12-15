#!/usr/bin/env python3
"""Short links to things on Google Drive (forms, documents, folders), for students to type from the board:
tinyurl.com/<alias>. Knows nothing of what it shortens: callers (scripts/test_links.py for the tests of a lesson)
decide what needs a short link.

Usage:
  python3 scripts/short_links.py make <url> [--grade N] [--title T] [--dry-run]   # the short link of a URL (once)
  python3 scripts/short_links.py show <url>                                       # its short link, if it has one
  python3 scripts/short_links.py list                                             # every short link

URLs: Google Drive, Docs, Sheets, Slides and Forms only (ALLOWED_HOSTS), https.
The alias: alias of data/config/short-links.md (e.g. "inf{grade}{code}"), {grade} the grade the thing is for
(empty without --grade), {code} digits random digits, so students cannot guess the next link. Lower case letters
and digits only, 5-30 characters (students type it). A taken alias: another code, up to TRIES times.

TinyURL api-create.php, no account: the same alias for the same URL returns it again; a taken alias answers
HTTP 422. Before it is saved, the short link is opened (without following it) and must redirect to the URL.
Every short link is a row of the registry data/short-links.md (short link, URL, title, grade, date made), one per
URL: a URL that has one never gets another. TinyURL links cannot be changed or deleted; a new URL (e.g. a
replaced form) gets a new short link, the old one keeps pointing to the old URL.
With ATA_OFFLINE set (the tests: tests/_data.py) TinyURL is never called.
Standard library only. No language-specific literals.
"""
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import lessons as L

CONFIG = L.DATA / "config/short-links.md"
REGISTRY = L.DATA / "short-links.md"   # one for the main lessons and every track: a URL has one short link
ALLOWED_HOSTS = ("docs.google.com", "drive.google.com")
API = "https://tinyurl.com/api-create.php"
HOST = "tinyurl.com"
TRIES = 5
TIMEOUT = 20
USER_AGENT = "ai-teaching-assistant"
ALIAS = re.compile(r"[a-z0-9]{5,30}")


class ShortError(Exception):
    pass


def config():
    """(alias template, number of random digits) from data/config/short-links.md."""
    fm = L.frontmatter(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    template, digits = str(fm.get("alias") or ""), str(fm.get("digits", ""))
    if "{code}" not in template or not digits.isdigit() or int(digits) < 1:
        raise ShortError(f"No alias with {{code}} or no digits in {CONFIG}")
    return template, int(digits)


def new_alias(grade, template, digits):
    alias = template.format(grade="" if grade is None else grade,
                            code="".join(secrets.choice("0123456789") for _ in range(digits)))
    if not ALIAS.fullmatch(alias):
        raise ShortError(f"Alias '{alias}' from {CONFIG.name}: 5-30 lower case letters and digits only")
    return alias


def check_url(url):
    parts = urllib.parse.urlsplit(url or "")
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ShortError(f"Not a link to Google Drive ({', '.join(ALLOWED_HOSTS)}): '{url}'")


# ---------- the registry ----------
def rows():
    """[{short, url, title, grade, created}] of the registry, in its order."""
    if not REGISTRY.exists():
        return []
    keys = ("short", "url", "title", "grade", "created")
    return [dict(zip(keys, r)) for r in L.table_rows(REGISTRY.read_text(encoding="utf-8")) if len(r) >= 2]


def find(url):
    """The short link of a URL from the registry, or None. No network."""
    return next((r["short"] for r in rows() if r["url"] == url), None)


def add_row(short, url, title, grade):
    if not REGISTRY.exists():
        raise ShortError(f"No registry {REGISTRY}: create it from docs/FORMAT.md")
    cell = lambda v: " ".join(str(v).replace("|", "/").split())
    row = f"| {short} | {url} | {cell(title)} | {'' if grade is None else grade} | {date.today().isoformat()} |"
    text = REGISTRY.read_text(encoding="utf-8").rstrip("\n")
    REGISTRY.write_text(text + "\n" + row + "\n", encoding="utf-8")


# ---------- TinyURL ----------
def offline():
    """Tests set ATA_OFFLINE (tests/_data.py): no link is ever made on TinyURL from a test."""
    if os.environ.get("ATA_OFFLINE"):
        raise ShortError("offline (ATA_OFFLINE): no network in tests")


def request(url, alias):
    """The short link TinyURL gives for the URL under this alias; None when the alias is taken."""
    offline()
    query = urllib.parse.urlencode({"url": url, "alias": alias})
    req = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            text = r.read().decode("utf-8", "replace").strip()
    except urllib.error.HTTPError as e:
        if e.code == 422:
            return None
        raise ShortError(f"TinyURL answered HTTP {e.code}") from None
    except (urllib.error.URLError, OSError) as e:
        raise ShortError(f"TinyURL not reachable ({e})") from None
    if text != f"https://{HOST}/{alias}":
        raise ShortError(f"TinyURL answered '{text[:80]}' instead of the short link")
    return text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def target(short):
    """Where the short link redirects to (its Location), without following it."""
    offline()
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(short, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            return r.headers.get("Location", "")
    except urllib.error.HTTPError as e:
        return e.headers.get("Location", "") if 300 <= e.code < 400 else ""
    except (urllib.error.URLError, OSError) as e:
        raise ShortError(f"Short link not reachable ({e})") from None


def display(short):
    """The short link as students type it: without https://."""
    return re.sub(r"^https?://", "", short or "")


def ensure(url, grade=None, title="", dry=False):
    """The short link of a URL: (state, short). States: kept (in the registry), would_make (dry), made."""
    check_url(url)
    short = find(url)
    if short:
        return "kept", short
    if dry:
        return "would_make", None
    template, digits = config()
    for _ in range(TRIES):
        short = request(url, new_alias(grade, template, digits))
        if short:
            break
    else:
        raise ShortError(f"{TRIES} aliases in a row were taken: raise digits in {CONFIG.name}")
    where = target(short)
    if where != url:
        raise ShortError(f"{short} leads to '{where or 'nowhere'}', not to {url}: not saved")
    add_row(short, url, title, grade)
    return "made", short


def main():
    args, opts, dry = [], {}, "--dry-run" in sys.argv
    rest = [a for a in sys.argv[1:] if a != "--dry-run"]
    while rest:
        a = rest.pop(0)
        if a in ("--grade", "--title") and rest:
            opts[a[2:]] = rest.pop(0)
        else:
            args.append(a)
    try:
        if args == ["list"]:
            for r in rows():
                print(f"{display(r['short']):<26} {r.get('grade', ''):<3} {r.get('created', ''):<11} {r.get('title', '')}")
            return
        if len(args) != 2 or args[0] not in ("make", "show"):
            sys.exit(__doc__)
        if args[0] == "show":
            short = find(args[1])
            print(display(short) if short else "No short link")
            return
        state, short = ensure(args[1], opts.get("grade"), opts.get("title", ""), dry)
    except ShortError as e:
        sys.exit(f"Short link not made: {e}")
    print("Would make a short link" if state == "would_make" else f"{display(short)} ({state})")


if __name__ == "__main__":
    main()
