"""Merge each outlet's RSS feeds and news sitemaps into data/articles.jsonl.

Run it daily or more often: sources only list the last day or two, so the archive
gets deeper with each run. Only headline, short summary and link are kept, and
article pages are never opened.

Every URL is checked against the site's robots.txt first, for this script's own
name and for Claude-User, because headlines are later labelled by Claude. A site
that tells either to stay out is skipped.
"""
import gzip
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import requests
import truststore
from bs4 import BeautifulSoup
from dateutil import parser as dates

truststore.inject_into_ssl()

ROOT = Path(__file__).parent
ARTICLES = ROOT / "data" / "articles.jsonl"
AGENT = "india-news-lens"
HEADERS = {"User-Agent": f"Mozilla/5.0 (compatible; {AGENT}/0.1; research prototype)"}
SUMMARY_WORDS = 60  # same cap for every outlet, so none is judged on more text than another
MAX_CHILD_SITEMAPS = 12


def clean(html, words=SUMMARY_WORDS):
    text = BeautifulSoup(html or "", "html.parser").get_text(" ")
    parts = re.sub(r"\s+", " ", text).strip().split(" ")
    return " ".join(parts[:words]) + ("…" if len(parts) > words else "")


def to_utc(value):
    try:
        parsed = dates.parse(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


def key(url):
    parts = urlsplit(url)
    return hashlib.sha1((parts.netloc.removeprefix("www.") + parts.path.rstrip("/")).encode()).hexdigest()[:12]


class Blocked(Exception):
    pass


def get(url, robots):
    host = urlsplit(url).netloc
    if host not in robots:
        rules = RobotFileParser()
        resp = requests.get(f"https://{host}/robots.txt", headers=HEADERS, timeout=30)
        if resp.status_code in (401, 403):      # refusing even robots.txt means: don't read this site
            rules.disallow_all = True
        else:
            rules.parse(resp.text.splitlines() if resp.ok else [])
        robots[host] = rules
    for agent in (AGENT, "Claude-User"):
        if not robots[host].can_fetch(agent, url):
            raise Blocked(f"robots.txt disallows {agent}")
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    body = resp.content
    return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body


def from_feed(url, robots):
    for e in feedparser.parse(get(url, robots)).entries:
        summary = clean(e.get("summary"))
        if len(summary) < 40 and e.get("content"):
            summary = clean(e["content"][0].get("value"))
        yield e.get("link"), e.get("title"), summary, e.get("published") or e.get("updated")


def from_sitemap(url, robots):
    soup = BeautifulSoup(get(url, robots), "xml")
    for child in soup.find_all("sitemap")[:MAX_CHILD_SITEMAPS]:
        yield from from_sitemap(child.loc.text.strip(), robots)
    for u in soup.find_all("url"):
        title = u.find("title")
        when = u.find("publication_date") or u.find("lastmod")
        if u.loc and title:
            yield u.loc.text.strip(), title.text, "", when.text if when else None


def collect(oid, outlet):
    rows, problems, robots = {}, [], {}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sources = [(from_feed, u) for u in outlet["feeds"]] + [(from_sitemap, u) for u in outlet["sitemaps"]]
    for read, url in sources:
        try:
            for link, title, summary, when in read(url, robots):
                title = clean(title, 60)
                if link and title and link.startswith(("https://", "http://")):     # never pass on a javascript: link
                    row = {"id": key(link), "outlet": oid, "title": title, "summary": summary,
                           "url": link.split("?")[0], "published": to_utc(when), "fetched": now}
                    rows[row["id"]] = merge(rows.get(row["id"]), row)
        except (requests.RequestException, Blocked) as err:
            problems.append(f"{url}: {err}")
    return oid, rows, problems


def merge(old, new):
    """Keep the first headline seen, but fill in a summary or date that was missing."""
    if not old:
        return new
    return {**old, "summary": old["summary"] or new["summary"], "published": old["published"] or new["published"]}


def load():
    if not ARTICLES.exists():
        return {}
    with ARTICLES.open(encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f)}


def main():
    outlets = json.loads((ROOT / "outlets.json").read_text(encoding="utf-8"))
    store, status = load(), {}
    with ThreadPoolExecutor(8) as pool:
        for oid, rows, problems in pool.map(lambda item: collect(*item), outlets.items()):
            new = sum(i not in store for i in rows)
            status[oid] = len(rows)
            for i, row in rows.items():
                store[i] = merge(store.get(i), row)
            with_summary = sum(bool(r["summary"]) for r in rows.values())
            print(f"{oid:13} {len(rows):5} listed, {new:5} new, {with_summary:4} with summary")
            for p in problems:
                print(f"{'':13} FAILED {p}")
    if "--keep-days" in sys.argv:       # the published site only needs recent headlines
        cutoff = (datetime.now(timezone.utc) - timedelta(days=int(sys.argv[sys.argv.index("--keep-days") + 1]))).isoformat()
        store = {i: r for i, r in store.items() if (r["published"] or r["fetched"]) >= cutoff}
    ARTICLES.parent.mkdir(exist_ok=True)
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "data" / "status.json").write_text(json.dumps(status), encoding="utf-8")    # 0 means the outlet refused or failed
    with ARTICLES.open("w", encoding="utf-8") as f:
        for r in store.values():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"total {len(store)} articles")
    if len({r["outlet"] for r in store.values()}) < len(outlets) / 2:
        sys.exit("Fewer than half the outlets answered, so the page would be misleading. Not publishing.")


if __name__ == "__main__":
    main()
