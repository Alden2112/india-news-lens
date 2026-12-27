"""Build public/index.html, the page people read. Needs no labels and no hand-picked stories.

It shows who covered each story and how they headlined it. In India and Business stories, each outlet's main
headline carries an experimental lean label from lean.py, with buttons for readers to agree or disagree. It never
scores or ranks outlets.
"""
import base64
import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import numpy as np
from jinja2 import Environment, FileSystemLoader
from sklearn.cluster import AgglomerativeClustering

import lean
from cluster import components, embed, split, window
from collect import ROOT, active_outlets, load
from make_batch import blind
from match import DIGEST

REPO_URL = "https://github.com/Alden2112/india-news-lens"
CONTACT = REPO_URL + "/issues/new"     # where readers report mistakes
SHOW_OWNERS = False                    # set to True once a person has checked ownership.json against its sources
SHOW_LEAN = True                       # experimental lean labels and the agree/disagree buttons
LABELS_DEFAULT = True                  # readers see the labels until they switch them off; False hides them until switched on

OPERATOR = None                        # who runs the site, named on /about once set; until then it says "an individual"
CONTACT_EMAIL = None                   # shown on /contact and /privacy once set; until then, people write through GitHub issue forms
ISSUE_FORM = REPO_URL + "/issues/new?template="      # the forms in .github/ISSUE_TEMPLATE/
# The times /contact promises for grievances (also written in .github/ISSUE_TEMPLATE/grievance.yml). The IT Rules 2021
# (Rules 10 and 11) set these for publishers: acknowledge within 24 hours, decide within 15 days. Whether those rules
# apply to this site is still being checked with a lawyer. Either way, the owner must be able to keep to whatever is promised.
ACKNOWLEDGE_HOURS, DECIDE_DAYS = 24, 15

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
MAX_HEADS = 5       # headlines shown per outlet per story
NOT_ARTICLE = set("video videos videoshow podcast podcasts live liveblog live-blog live-updates photos photo photogallery photo-gallery "
                  "photostory gallery web-stories webstories web-story visualstories".split())
LIVE_SLUG = re.compile(r"(?:^|-)(?:live-?updates|liveblog)(?:-|\.|$)")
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


def is_article(url):
    """False for video, podcast, live-blog, photo-gallery and web-story links, judged by the parts of the address."""
    parts = urlsplit(url).path.lower().split("/")
    return not (NOT_ARTICLE & set(parts) or any(LIVE_SLUG.search(p) for p in parts))


def main_first(heads, cap=MAX_HEADS):
    """One outlet's headlines, most typical first, but led by its most typical article rather than a video or live blog."""
    lead = next((r for r in heads if is_article(r["url"])), heads[0] if heads else None)
    return [lead] + [r for r in heads if r is not lead][:cap - 1] if lead else []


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
    outlets, owners = active_outlets(), read("ownership.json")["outlets"]
    store = {i: r for i, r in load().items() if r["outlet"] in outlets}      # no headlines kept from an outlet since paused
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
            cells.append({"outlet": o, "heads": main_first(mine)})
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
    policy = (f"default-src 'none'; script-src {hashes}; connect-src 'self'; img-src 'self'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
              "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return (f"/*\n  Content-Security-Policy: {policy}\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n"
            "  Permissions-Policy: camera=(), microphone=(), geolocation=()\n"
            "  ! Access-Control-Allow-Origin\n")      # Cloudflare adds "*" by default: other sites shouldn't read the page's data


AI_CRAWLERS = ["GPTBot", "ClaudeBot", "anthropic-ai", "CCBot", "Google-Extended", "Applebot-Extended", "Bytespider",
               "meta-externalagent", "cohere-ai", "cohere-training-data-crawler", "Diffbot", "PerplexityBot", "Amazonbot",
               "Omgilibot", "Timpibot", "ImagesiftBot"]
NOT_FOUND = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             '<meta name="robots" content="noindex"><title>Not found · India News Lens</title></head>'
             '<body style="font:18px/1.6 system-ui,sans-serif;max-width:40rem;margin:4rem auto;padding:0 20px">'
             '<h1>Nothing here</h1><p><a href="/">Go to today\'s stories</a> or read <a href="/api">about the data API</a>.</p></body></html>')


def story_ids(stories):
    """Give each story a short id made from its main headline, so a link to it (#id) still works after the next update.

    The page and the API use the same ids. Running it again keeps the ids already given.
    """
    ids = set()
    for s in stories:
        sid = s.get("id") or lean.key(s["head"]["title"])[:12]
        while sid in ids:
            sid = lean.key(sid)[:12]
        ids.add(sid)
        s["id"] = sid
    return stories


def page_data(d):
    """What the page's script (templates/compare.html) reads."""
    story_ids(d["stories"])
    return {
        "updated": d["updated"], "updated_iso": d["updated_iso"], "hours": d["hours"], "n_read": d["n_read"],
        "n_up": d["n_up"], "down": d["down"], "topics": d["topics"], "repo": d["repo"], "contact": d["contact"],
        "labels_default": LABELS_DEFAULT, "lean_topics": list(lean.TOPICS) if d.get("show_lean") else [],
        "outlets": [{k: o[k] for k in ("id", "name", "side", "kind", "partial", "down")} for o in d["outlets"]],
        "stories": [{"id": s["id"], "topic": s["topic"], "headline": s["head"]["title"], "by": s["by"], "n": s["n"], "abroad": s["abroad"],
                     "latest": s["latest"], "lean": s["lean"],
                     "cells": [{"outlet": c["outlet"]["id"], "heads": [{k: h.get(k) for k in ("title", "url", "published", "lean")} for h in c["heads"]]}
                               for c in s["cells"]]} for s in d["stories"]],
        "gaps": [{"outlet": g["row"]["outlet"], "title": g["row"]["title"], "url": g["row"]["url"], "published": g["row"]["published"],
                  "nearest": {"outlet": g["nearest"]["outlet"], "title": g["nearest"]["title"], "url": g["nearest"]["url"]}} for g in d["gaps"]],
    }


def in_api(o):
    """Outlets whose terms allow only personal use (outlets.json, FEEDS.md) stay on the page, but the API leaves out their headlines."""
    return o.get("terms", {}).get("status") != "personal-use-only"


NOT_IN_API = "Its terms allow personal use only, so the API leaves out its headlines."


def api_data(d):
    """What the data API serves: only the current snapshot, and only each outlet's main headline."""
    stories = []
    for s in story_ids(d["stories"]):
        heads, missing = [], {"not_found": [], "cannot_tell": [], "unreadable": [], "not_in_api": []}
        for c in s["cells"]:
            o = c["outlet"]
            if c["heads"] and not in_api(o):
                missing["not_in_api"].append(o["id"])
            elif c["heads"]:
                h = c["heads"][0]
                item = {"outlet": o["id"], "title": h["title"], "url": h["url"], "published": h["published"]}
                if h.get("lean"):
                    item["lean"] = {"label": h["lean"]["label"], "voice": h["lean"]["voice"], "reason": h["lean"]["why"],
                                    "checked_by_person": h["lean"]["checked"], "experimental": True}
                heads.append(item)
            else:
                missing["unreadable" if o["down"] else "cannot_tell" if o["partial"] else "not_found"].append(o["id"])
        shared = in_api(next(o for o in d["outlets"] if o["id"] == s["head"]["outlet"]))
        head = s["head"] if shared else heads[0] if heads else {"title": None, "outlet": None}     # else the first headline the API may show
        stories.append({"id": s["id"], "topic": s["topic"], "headline": head["title"], "headline_outlet": head["outlet"],
                        "outlets_covering": s["n"], "abroad": s["abroad"], "latest": s["latest"], "lean": s["lean"],
                        "headlines": heads, **missing})
    outlets = []
    for o in d["outlets"]:
        item = {k: o[k] for k in ("id", "name", "side", "kind", "partial", "down")}
        item["in_api"] = in_api(o)
        if not item["in_api"]:
            item["why_not_in_api"] = NOT_IN_API
        outlets.append(item)
    return {"updated": d["updated_iso"], "window_hours": d["hours"], "stories": stories, "outlets": outlets}


def robots():
    """Known AI-training crawlers are asked to stay off the whole site; every crawler stays out of the API and data files."""
    return ("# India News Lens. Headlines belong to their publishers. Data for other services: /api\n\n"
            + "".join(f"User-agent: {bot}\n" for bot in AI_CRAWLERS) + "Disallow: /\n\n"
            + "User-agent: *\nDisallow: /api/\nDisallow: /private/\n")


PAGES = {"about": "About", "methodology": "Methodology", "corrections": "Corrections", "privacy": "Privacy", "terms": "Terms", "contact": "Contact"}
# What the front page keeps in the browser's localStorage, by key prefix, as /privacy describes it.
# tests/test_pages.py fails if templates/compare.html stores anything not listed here.
DEVICE_STORAGE = {"lean:": "which labels you voted on, so the page doesn't ask you again",
                  "show-labels": "whether you chose to show or hide the experimental labels"}


def long_date(stamp):
    """'2026-12-20' as '20 Dec 2026'; anything else as it is."""
    try:
        d = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return stamp or ""
    return f"{d.day} {d:%b %Y}"


def corrections(overrides, store, shown, names):
    """Labels a person corrected (lean_overrides.json), newest first, for /corrections.

    Headline, outlet and old label come from the correction itself when review_votes.py recorded them, otherwise from
    the current page or the label store; they may be unknown for old corrections.
    """
    rows = []
    for n, (k, fix) in enumerate(overrides.items()):
        seen, made = shown.get(k, {}), store.get(k, {})
        outlet = fix.get("outlet") or seen.get("outlet")
        rows.append({"n": n, "date": fix.get("date", ""), "day": long_date(fix.get("date")), "label": fix["label"], "note": fix.get("note", ""),
                     "headline": fix.get("title") or seen.get("title") or made.get("title"), "outlet": names.get(outlet, outlet),
                     "was": fix.get("was") or made.get("label")})
    return sorted(rows, key=lambda r: (r["date"], r["n"]), reverse=True)


def write_pages(env, out, data):
    """The plain pages every footer links to: about, methodology, corrections, privacy, terms and contact. No script."""
    overrides = json.loads(lean.OVERRIDES.read_text(encoding="utf-8")) if lean.OVERRIDES.exists() else {}
    outlets = data["outlets"]
    shown = data["lean_shown"]
    models = sorted({v["model"] for v in shown.values() if v.get("model") != "person"}) or [lean.MODEL]
    common = {"pages": PAGES, "repo": REPO_URL, "operator": OPERATOR, "email": CONTACT_EMAIL,
              "forms": {name: ISSUE_FORM + name + ".yml" for name in ("mistake", "grievance", "api-key")},
              "ack_hours": ACKNOWLEDGE_HOURS, "decide_days": DECIDE_DAYS, "device": list(DEVICE_STORAGE.values()),
              "n_outlets": len(outlets), "n_india": sum(o["side"] != "international" for o in outlets),
              "n_abroad": sum(o["side"] == "international" for o in outlets), "hours": HOURS, "min_outlets": MIN_OUTLETS,
              "models": models, "effort": lean.EFFORT, "batch": lean.BATCH,
              "corrections": corrections(overrides, lean.load(), shown, {o["id"]: o["name"] for o in outlets})}
    for name, title in PAGES.items():
        html = env.get_template(f"pages/{name}.html").render(page=name, title=title, **common)
        (out / f"{name}.html").write_text(html, encoding="utf-8", newline="\n")


def main():
    data = build()
    out = ROOT / "public"
    (out / "private").mkdir(parents=True, exist_ok=True)
    blob = json.dumps(page_data(data), ensure_ascii=False, separators=(",", ":"))
    blob = blob.replace("</", "<\\/").replace("<!--", "\\u003c!--")       # keep the data from closing its <script> tag
    template = (ROOT / "templates" / "compare.html").read_text(encoding="utf-8")
    assert template.count("/*DATA*/") == 1
    html = template.replace("/*DATA*/", blob)
    (out / "index.html").write_text(html, encoding="utf-8", newline="\n")      # fixed line endings, so the script matches its hash
    (out / "_headers").write_text(headers(html), encoding="utf-8", newline="\n")
    (out / "robots.txt").write_text(robots(), encoding="utf-8", newline="\n")
    # Not served to the public (functions/private/ answers 404); the vote and API functions read them internally.
    (out / "private" / "lean.json").write_text(json.dumps(data["lean_shown"], ensure_ascii=False), encoding="utf-8")
    (out / "private" / "api.json").write_text(json.dumps(api_data(data), ensure_ascii=False), encoding="utf-8")
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True, trim_blocks=True, lstrip_blocks=True)
    (out / "api.html").write_text(env.get_template("api.html").render(repo=REPO_URL, contact=CONTACT, updated=data["updated"],
                                                                      hours=HOURS, n_stories=len(data["stories"])),
                                  encoding="utf-8", newline="\n")
    write_pages(env, out, data)      # /about, /methodology, /corrections, /privacy, /terms, /contact
    (out / "404.html").write_text(NOT_FOUND, encoding="utf-8", newline="\n")      # unknown addresses get a real 404, not the front page
    shutil.copytree(ROOT / "static", out, dirs_exist_ok=True)      # icons and the share picture (made by make_images.py)
    print(f"public/index.html: {len(data['stories'])} stories from {data['n_read']} headlines, {len(data['gaps'])} reported only abroad")
    return data


if __name__ == "__main__":
    main()
