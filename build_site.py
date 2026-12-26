"""Build public/index.html, the page people read. Needs no labels and no hand-picked stories.

It shows who covered each story and how they headlined it. In India and Business stories, each outlet's main
headline carries an experimental lean label from lean.py, with buttons for readers to agree or disagree. It never
scores or ranks outlets.
"""
import base64
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import numpy as np
from jinja2 import Environment, FileSystemLoader
from sklearn.cluster import AgglomerativeClustering

import lean
from cluster import components, embed, split, window
from collect import ROOT, load
from make_batch import blind
from match import DIGEST

REPO_URL = "https://github.com/Alden2112/india-news-lens"
CONTACT = REPO_URL + "/issues/new"     # where readers report mistakes
SHOW_OWNERS = False                    # set to True once a person has checked ownership.json against its sources
SHOW_LEAN = True                       # experimental lean labels and the agree/disagree buttons

HOURS = 36          # how far back the page looks
MIN_OUTLETS = 3     # a story needs this many outlets to be listed
MAX_STORIES = 120
MERGE = 0.18        # join groups whose centres are closer than this (checked by hand: 0.20 starts mixing stories)
ATTACH = 0.73       # a foreign headline this close to an Indian one belongs to its story
NO_MATCH = 0.72     # below this, no Indian headline is close enough to call the same story
IST = timezone(timedelta(hours=5, minutes=30))

SECTIONS = {
    "India": "india india-news city cities politics elections karnataka tamil-nadu kerala delhi mumbai judiciary governance national news-updates india-today-insight telangana-news tamil-nadu-news kolkata-news "
             "regionals crime west-bengal uttar-pradesh bihar haryana telangana chhattisgarh bengaluru maharashtra rajasthan madhya-pradesh punjab gujarat assam jharkhand odisha andhra-pradesh",
    "World": "world world-news global-news us-news diplomacy international",
    "Business": "business business-news economy markets money companies budget business-economy",
    "Technology": "technology tech sci-tech science artificial-intelligence gadgets technology-science tech-and-auto",
    None: "sport sports cricket football entertainment movies tv etimes web-series bollywood lifestyle life-style life-and-style astrology horoscopes "
          "horoscope food travel fashion viral trending trending-news offbeat photogallery photos education education-today education-career jobs "
          "brandit brandstudio dhbrandpr dhbrandspot genesis initiatives info sponsored magazine feature health "
          "entertainment-news hollywood auto spiritual religion astro videos brand-wire bl-news",
}
TOPIC_OF = {s: topic for topic, names in SECTIONS.items() for s in names.split()}
INDIA = re.compile(r"\b(Indian?s?|Modi|Delhi|Mumbai|Kashmir|Bengal|Punjab|Assam|Manipur|Kerala|Keralam|Tamil|Gujarat|Hindus?|BJP|Adani|Gandhi)\b")


def topic(rows):
    """The section most outlets filed the story under. None means sport, film and similar, which the page leaves out."""
    votes = Counter()
    for r in rows:
        for part in urlsplit(r["url"]).path.lower().split("/")[1:4]:
            if part in TOPIC_OF:
                votes[TOPIC_OF[part]] += 1
                break
    if votes:
        return votes.most_common(1)[0][0]
    return "India" if any(INDIA.search(r["title"]) for r in rows) else "World"


def unit(v):
    return v / np.linalg.norm(v)


def group(rows, vecs):
    """Headline groups covering the same story, as lists of row numbers."""
    small = [s for g in components(vecs) for s in split(g, vecs)]
    small = [s for s in small if len({rows[i]["outlet"] for i in s}) >= 2]
    if len(small) < 2:
        return small
    centres = np.array([unit(vecs[s].mean(0)) for s in small])
    marks = AgglomerativeClustering(n_clusters=None, distance_threshold=MERGE, metric="cosine", linkage="average").fit_predict(centres)
    merged = {}
    for mark, s in zip(marks, small):
        merged.setdefault(mark, []).extend(s)
    return list(merged.values())


def attach_foreign(groups, rows, vecs, foreign):
    """Add foreign headlines the grouping missed, when their closest Indian headline is already in a story."""
    home = {i: g for g in groups for i in g}
    local = [i for i, r in enumerate(rows) if r["outlet"] not in foreign]
    if not local:
        return
    for i, r in enumerate(rows):
        if r["outlet"] in foreign and i not in home and INDIA.search(r["title"]):
            near = vecs[local] @ vecs[i]
            best = int(near.argmax())
            if near[best] >= ATTACH and local[best] in home:
                home[local[best]].append(i)


def only_abroad(rows, vecs, foreign):
    """Foreign headlines about India with no close Indian headline, each with the nearest one found."""
    local = [i for i, r in enumerate(rows) if r["outlet"] not in foreign]
    out = []
    for i, r in enumerate(rows):
        if r["outlet"] in foreign and INDIA.search(r["title"]) and local:
            near = vecs[local] @ vecs[i]
            if near.max() < NO_MATCH:
                out.append({"row": r, "nearest": rows[local[int(near.argmax())]]})
    return sorted(out, key=lambda x: x["row"]["published"], reverse=True)


def unreadable(outlets, rows):
    """Outlets that gave us nothing this time. Saying they ran no headline would be unfair, so the page names them instead."""
    path = ROOT / "data" / "status.json"
    status = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    seen = {r["outlet"] for r in rows}
    return {oid for oid in outlets if status.get(oid) == 0 or oid not in seen}


def when(stamp):
    return datetime.fromisoformat(stamp).astimezone(IST)


def clock(stamp):
    t = when(stamp)
    return f"{t.day} {t:%b}, {t.hour % 12 or 12}:{t:%M} {'am' if t.hour < 12 else 'pm'}"


def build():
    read = lambda name: json.loads((ROOT / name).read_text(encoding="utf-8"))
    outlets, owners, store = read("outlets.json"), read("ownership.json")["outlets"], load()
    for oid, o in outlets.items():
        o["id"], o["owner"], o["partial"] = oid, owners[oid], o.get("partial", False)
        o["kind"] = o.get("kind", "abroad")      # paper, tv or web for Indian outlets
    foreign = {oid for oid, o in outlets.items() if o["side"] == "international"}
    usable = lambda rs: [{**r, "title": blind(r["title"])} for r in rs if not DIGEST.search(r["title"])]
    recent = window(store, HOURS)
    down = unreadable(outlets, recent)
    for oid, o in outlets.items():
        o["down"] = oid in down
    rows = usable(r for r in recent if r["outlet"] not in down)
    vecs = embed(rows)
    groups = group(rows, vecs)
    attach_foreign(groups, rows, vecs, foreign)

    stories = []
    for g in groups:
        members = [rows[i] for i in g]
        seen = {r["outlet"] for r in members}
        subject = topic(members)
        if len(seen) < MIN_OUTLETS or subject is None:
            continue
        centre = unit(vecs[g].mean(0))
        order = sorted(g, key=lambda i: -float(vecs[i] @ centre))     # most typical headline first
        cells = []
        for oid, o in outlets.items():
            mine = list({rows[i]["title"].lower(): rows[i] for i in order if rows[i]["outlet"] == oid}.values())
            cells.append({"outlet": o, "heads": mine})
        stories.append({"topic": subject, "head": rows[order[0]], "by": outlets[rows[order[0]]["outlet"]]["name"], "cells": cells,
                        "n": len(seen), "abroad": len(seen & foreign), "latest": max(r["published"] for r in members)})
    stories.sort(key=lambda s: (s["n"], s["latest"]), reverse=True)
    stories = stories[:MAX_STORIES]
    shown = lean.label_stories(stories) if SHOW_LEAN else {}
    lead = next((s for s in stories if s["topic"] in ("India", "Business")), stories[0] if stories else None)

    wide = usable(r for r in window(store) if r["outlet"] not in down)                                      # look back further before saying nothing was found
    gaps = only_abroad(wide, embed(wide), foreign)
    updated = max(r["fetched"] for r in store.values())
    return {"outlets": list(outlets.values()), "stories": stories, "lead": lead, "gaps": gaps,
            "topics": [t for t in SECTIONS if t and any(s["topic"] == t for s in stories)],
            "read": Counter(r["outlet"] for r in rows), "n_read": len(rows), "hours": HOURS,
            "n_india": len(set(outlets) - foreign - down), "n_abroad": len(foreign - down), "n_up": len(outlets) - len(down),
            "down": [outlets[o]["name"] for o in outlets if o in down],
            "updated": clock(updated), "updated_iso": updated, "repo": REPO_URL, "contact": CONTACT, "show_owners": SHOW_OWNERS,
            "show_lean": bool(shown), "lean_shown": shown}


def headers(html):
    """Cloudflare Pages reads these from public/_headers. Only the page's own script may run, so nothing in a headline or link can."""
    hashes = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in re.findall(r"<script>(.*?)</script>", html, re.S))
    policy = (f"default-src 'none'; script-src {hashes}; connect-src 'self'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
              "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return (f"/*\n  Content-Security-Policy: {policy}\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n"
            "  Permissions-Policy: camera=(), microphone=(), geolocation=()\n")


def main():
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters["clock"] = clock
    data = build()
    out = ROOT / "public"
    out.mkdir(exist_ok=True)
    html = env.get_template("site.html").render(**data)
    (out / "index.html").write_text(html, encoding="utf-8", newline="\n")      # fixed line endings, so the script matches its hash
    (out / "_headers").write_text(headers(html), encoding="utf-8", newline="\n")
    (out / "lean.json").write_text(json.dumps(data["lean_shown"], ensure_ascii=False), encoding="utf-8")   # the vote endpoint checks votes against this
    print(f"public/index.html: {len(data['stories'])} stories from {data['n_read']} headlines, {len(data['gaps'])} reported only abroad")
    return data


if __name__ == "__main__":
    main()
