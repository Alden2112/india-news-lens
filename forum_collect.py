"""Collect public posts about the 25 stories and about Indian media bias from open forums.

Sources: Bluesky, Mastodon and Lemmy, through their public APIs, at a slow pace.
Reddit, YouTube and Quora are not used because they don't allow automated reading.
Author names are never stored, only a one-way code so one person counts once.
"""
import hashlib
import json
import re
import secrets
import sys
import time

import requests
import truststore
from bs4 import BeautifulSoup

from collect import HEADERS, ROOT

truststore.inject_into_ssl()
SALT = secrets.token_hex(8)     # new each run and not saved, so codes can't be traced back
STORY_SINCE, BIAS_SINCE = "2026-12-14", "2026-06-01"

STORY_QUERIES = {
    "india-eu-fta": ["India EU trade deal", "India EU FTA"], "india-us-trade": ["India US trade deal", "Modi Trump tariffs"],
    "saurav-das-passport": ["Saurav Das"], "congress-leader-shot": ["Kamal Kishore Sharma"], "nishad-protest": ["Sanjay Nishad"],
    "modi-zelenskyy": ["Modi Zelenskyy"], "bengal-mine": ["Asansol mine", "Chinakuri", "Bengal coal mine"], "ed-messi-kerala": ["Messi Kerala ED"],
    "vijay-land": ["Vijay Porur NOC"], "mp-situps": ["sit-ups tribal women"], "chhattisgarh-assembly": ["Chhattisgarh Assembly"],
    "dimagi-naxal": ["Dimagi Naxal", "Dimaagi Naxal"], "tn-suvs": ["Tamil Nadu MLAs SUV"], "gujarat-gurdwara": ["Gujarat gurdwara"],
    "bengal-ceo-fire": ["Kolkata election office fire"], "india-belgium": ["Modi Belgium"], "umar-khalid": ["Umar Khalid"],
    "un-peacekeepers": ["India peacekeepers Syria"], "essel-ed": ["Subhash Chandra ED"], "jk-nominations": ["J&K Assembly nominated", "Kashmir unelected assembly"],
    "up-journalist-nsa": ["Satyam Verma"], "karnataka-caste": ["Karnataka caste survey"], "abhishek-security": ["Abhishek Banerjee security"],
    "modi-rally-funding": ["Modi rally funding", "Modi diaspora rally"], "assam-demolitions": ["Assam demolitions", "Assam eviction"]}
BIAS_QUERIES = ["godi media", "Indian media bias", "Indian news channels", "Indian media propaganda", "unbiased news India",
                "NDTV Adani", "Republic TV", "Arnab Goswami", "Indian media trust", "Ground News India"]
# Terms used by critics of the government, by its supporters, and by neither, so no side is favoured by the search
MEDIA_SINCE = "2026-01-01"
MEDIA_QUERIES = {
    "critics": ["godi media", "गोदी मीडिया", "lapdog media India", "Modi media propaganda", "bikau media", "Adani NDTV", "Republic TV propaganda", "press freedom India"],
    "supporters": ["presstitute India", "Lutyens media", "anti-Hindu media", "anti-India media bias", "Western media India bias", "BBC anti India", "leftist media India", "The Wire fake news India"],
    "neutral": ["Indian media", "Indian news channels", "Indian TV news", "Indian journalism", "Indian journalists", "Aaj Tak", "Zee News", "Times Now", "India Today news",
                "The Hindu newspaper", "Indian Express newspaper", "OpIndia", "Ravish Kumar", "Indian news app", "trust Indian news"]}
MASTODON_TAGS = ["GodiMedia", "IndianMedia", "IndianPolitics"]


def get(url, **params):
    for wait in (0, 10):
        time.sleep(wait or 1.2)
        r = requests.get(url, params=params, headers=HEADERS, timeout=30)
        if r.status_code != 429:
            break
    return r.json() if r.ok else {}


def row(source, topic, author, text, when, link, bot=False):
    return {"source": source, "topic": topic, "author": hashlib.sha256((SALT + author).encode()).hexdigest()[:10],
            "text": re.sub(r"\s+", " ", text).strip(), "when": when, "has_link": link, "bot": bot}


def bluesky(topic, query, since):
    for p in get("https://api.bsky.app/xrpc/app.bsky.feed.searchPosts", q=query, limit=100, sort="latest", since=f"{since}T00:00:00Z").get("posts", []):
        rec = p["record"]
        embed = rec.get("embed", {}).get("$type", "")
        yield row("bluesky", topic, p["author"]["did"], rec.get("text", ""), rec.get("createdAt"), "external" in embed or "http" in rec.get("text", ""))


def lemmy(topic, query, since):
    for c in get("https://lemmy.world/api/v3/search", q=query, type_="Comments", sort="New", limit=50).get("comments", []):
        if c["comment"]["published"] >= since:
            yield row("lemmy", topic, c["creator"]["actor_id"], c["comment"]["content"], c["comment"]["published"], False, c["creator"].get("bot_account", False))


def mastodon(topic, tag, since):
    posts = get(f"https://mastodon.social/api/v1/timelines/tag/{tag}", limit=40)
    for p in posts if isinstance(posts, list) else []:
        if p["created_at"] >= since:
            yield row("mastodon", topic, p["account"]["url"], BeautifulSoup(p["content"], "html.parser").get_text(" "), p["created_at"],
                      bool(p.get("card")), p["account"]["bot"])


def save(rows, name):
    seen, unique = set(), []
    for r in rows:
        k = (r["topic"], r["author"], r["text"][:80].lower())
        if k not in seen and len(r["text"]) > 15:
            seen.add(k)
            unique.append(r)
    (ROOT / "data" / name).write_text(json.dumps(unique, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(unique), "posts from", len({r["author"] for r in unique}), "authors")


def media():
    """Only the question of what people say about Indian news media, since January."""
    rows = []
    for side, queries in MEDIA_QUERIES.items():
        for q in queries:
            got = [*bluesky(side, q, MEDIA_SINCE), *lemmy(side, q, MEDIA_SINCE)]
            print(f"{side:10} {q:28} {len(got)}")
            rows += got
    for tag in ["GodiMedia", "IndianMedia", "IndianJournalism", "PressFreedomIndia"]:
        rows += mastodon("neutral" if tag != "GodiMedia" else "critics", tag, MEDIA_SINCE)
    save(rows, "forum_media.json")


def main():
    if "--media" in sys.argv:
        return media()
    rows = []
    for topic, queries in STORY_QUERIES.items():
        for q in queries:
            rows += bluesky(topic, q, STORY_SINCE)
            rows += lemmy(topic, q, STORY_SINCE)
    for q in BIAS_QUERIES:
        rows += bluesky("media-bias", q, BIAS_SINCE)
        rows += lemmy("media-bias", q, BIAS_SINCE)
    for tag in MASTODON_TAGS:
        rows += mastodon("media-bias", tag, BIAS_SINCE)
    save(rows, "forum.json")


if __name__ == "__main__":
    main()
