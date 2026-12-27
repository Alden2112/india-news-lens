import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
import build_site
from build_site import attach_foreign, clock, headers, only_abroad, topic, unreadable

FOREIGN = {"bbc"}


def row(outlet, title, url="https://x.com/a/b", published="2026-12-17T10:00:00+00:00"):
    return {"outlet": outlet, "title": title, "url": url, "published": published}


def vec(angle):
    return np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])


def test_topic_follows_the_section_most_outlets_used():
    rows = [row("a", "t", "https://a.com/india/x"), row("b", "t", "https://b.com/news/business/x"), row("c", "t", "https://c.com/india-news/x")]
    assert topic(rows) == "India"


def test_sport_and_film_are_left_out():
    assert topic([row("a", "India win", "https://a.com/cricket/x"), row("b", "India win", "https://b.com/sports/x")]) is None


def test_topic_falls_back_to_the_headline():
    assert topic([row("a", "Modi visits Delhi")]) == "India"
    assert topic([row("a", "Storm hits Cuba")]) == "World"


def test_foreign_headline_joins_the_story_of_its_closest_indian_headline():
    rows = [row("toi", "Mine blast toll"), row("ht", "Mine blast"), row("bbc", "India mine explosion"), row("bbc", "Storm hits Cuba")]
    vecs, groups = np.array([vec(0), vec(5), vec(30), vec(10)]), [[0, 1]]
    attach_foreign(groups, rows, vecs, FOREIGN)
    assert groups == [[0, 1, 2]]


def test_only_abroad_lists_unmatched_india_headlines_with_the_nearest():
    rows = [row("toi", "Budget"), row("bbc", "India evictions"), row("bbc", "India budget"), row("bbc", "Cuba storm")]
    gaps = only_abroad(rows, np.array([vec(0), vec(80), vec(10), vec(90)]), FOREIGN)
    assert [g["row"]["title"] for g in gaps] == ["India evictions"]
    assert gaps[0]["nearest"]["title"] == "Budget"


def test_clock_shows_india_time():
    assert clock("2026-12-17T18:45:00+00:00") == "18 Dec, 12:15 am"


def test_outlets_that_refused_are_not_treated_as_having_skipped_the_news(tmp_path, monkeypatch):
    monkeypatch.setattr(build_site, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "status.json").write_text('{"toi": 50, "news18": 0, "ht": 10}')
    old_news18 = row("news18", "Saved from an earlier run")
    assert unreadable({"toi": {}, "news18": {}, "ht": {}}, [row("toi", "a"), old_news18]) == {"news18", "ht"}


def test_headers_allow_only_the_pages_own_script():
    text = headers("<p>x</p><script>let a=1</script>")
    assert "script-src 'sha256-" in text and "script-src 'unsafe-inline'" not in text
    assert headers("<script>let a=1</script>") != headers("<script>let a=2</script>")


def test_tv_channels_film_and_regional_sections_are_sorted():
    assert topic([row("a", "t", "https://www.timesnownews.com/entertainment-news/south/x"), row("b", "t", "https://news.abplive.com/entertainment/x")]) is None
    assert topic([row("a", "t", "https://www.newsx.com/regionals/x"), row("b", "t", "https://www.indiatvnews.com/west-bengal/x")]) == "India"


def test_robots_refusal_means_the_site_is_not_read(monkeypatch):
    import collect

    class Refused:
        status_code, ok, text = 403, False, ""

    monkeypatch.setattr(collect.requests, "get", lambda *a, **k: Refused())
    try:
        collect.get("https://refuses.example/news.xml", {})
    except collect.Blocked:
        return
    raise AssertionError("a site that refuses robots.txt was read anyway")


def _built():
    outlet = lambda oid, side="india", kind="paper", partial=False, down=False: {"id": oid, "name": oid.upper(), "side": side, "kind": kind,
                                                                               "partial": partial, "down": down}
    toi, ndtv, dd, bbc = outlet("toi"), outlet("ndtv", kind="tv", down=True), outlet("ddnews", kind="tv", partial=True), outlet("bbc", "international", "abroad")
    lean = {"key": "k1", "label": "critical", "voice": "quoted", "why": "Quotes critics", "checked": False}
    head = {"title": "Centre faces row", "url": "https://toi.example/a", "published": "2026-12-26T10:00:00+00:00", "outlet": "toi", "lean": lean}
    story = {"topic": "India", "head": head, "by": "TOI", "n": 1, "abroad": 0, "latest": head["published"], "lean": {"favourable": 0, "critical": 1, "neutral": 0},
             "cells": [{"outlet": toi, "heads": [head, {**head, "title": "Second TOI headline", "lean": None}]}, {"outlet": ndtv, "heads": []},
                       {"outlet": dd, "heads": []}, {"outlet": bbc, "heads": []}]}
    return {"stories": [story], "outlets": [toi, ndtv, dd, bbc], "updated_iso": "2026-12-26T10:00:00+00:00", "hours": 36}


def test_the_api_serves_main_headlines_only_and_says_why_outlets_are_missing():
    story = build_site.api_data(_built())["stories"][0]
    assert [h["title"] for h in story["headlines"]] == ["Centre faces row"]
    assert story["headlines"][0]["lean"] == {"label": "critical", "voice": "quoted", "reason": "Quotes critics", "checked_by_person": False, "experimental": True}
    assert (story["not_found"], story["cannot_tell"], story["unreadable"]) == (["bbc"], ["ddnews"], ["ndtv"])
    assert len(story["id"]) == 12


def test_robots_keeps_ai_crawlers_off_the_site_and_everyone_off_the_api():
    text = build_site.robots()
    ai_part, rest = text.split("User-agent: *")
    assert "User-agent: GPTBot" in ai_part and "User-agent: CCBot" in ai_part and "Disallow: /\n" in ai_part
    assert "Disallow: /api/" in rest and "Disallow: /private/" in rest and "Disallow: /\n" not in rest


def _built_with_restricted():
    """TOI's terms allow personal use only; The Hindu's don't restrict the API."""
    d = _built()
    toi, ndtv, dd, bbc = d["outlets"]
    toi["terms"] = {"status": "personal-use-only", "url": "https://toi.example/rss", "checked": "2026-12-27", "note": "personal use"}
    hindu = {"id": "thehindu", "name": "THEHINDU", "side": "india", "kind": "paper", "partial": False, "down": False,
             "terms": {"status": "unclear", "url": "https://hindu.example/rss", "checked": "2026-12-27", "note": "not read"}}
    head = {"title": "Opposition walks out", "url": "https://hindu.example/a", "published": "2026-12-26T09:00:00+00:00", "outlet": "thehindu", "lean": None}
    story = d["stories"][0]
    story["cells"].insert(0, {"outlet": hindu, "heads": [head]})
    d["outlets"].insert(0, hindu)
    return d


def test_the_api_leaves_out_headlines_of_outlets_whose_terms_allow_personal_use_only():
    api = build_site.api_data(_built_with_restricted())
    story = api["stories"][0]
    assert [h["outlet"] for h in story["headlines"]] == ["thehindu"]
    assert story["not_in_api"] == ["toi"]
    assert (story["headline"], story["headline_outlet"]) == ("Opposition walks out", "thehindu")     # TOI's lead headline is replaced
    text = json.dumps(api)
    assert "Centre faces row" not in text and "Second TOI headline" not in text and "toi.example/a" not in text


def test_the_api_outlet_list_keeps_restricted_outlets_and_says_why():
    outlets = {o["id"]: o for o in build_site.api_data(_built_with_restricted())["outlets"]}
    assert set(outlets) == {"thehindu", "toi", "ndtv", "ddnews", "bbc"}      # no outlet is dropped
    assert outlets["toi"]["in_api"] is False and "personal use" in outlets["toi"]["why_not_in_api"]
    assert all(o["in_api"] is True and "why_not_in_api" not in o for oid, o in outlets.items() if oid != "toi")


def test_a_story_with_only_restricted_headlines_has_no_headline_in_the_api():
    d = _built()
    d["outlets"][0]["terms"] = {"status": "personal-use-only"}
    story = build_site.api_data(d)["stories"][0]
    assert story["headlines"] == [] and story["headline"] is None and story["not_in_api"] == ["toi"]
    assert story["outlets_covering"] == 1


def test_the_page_still_shows_restricted_outlets():
    d = _built_with_restricted()
    d.update({k: None for k in ("updated", "n_read", "n_up", "down", "topics", "repo", "contact")}, gaps=[])
    page = build_site.page_data(d)
    assert [h["title"] for c in page["stories"][0]["cells"] if c["outlet"] == "toi" for h in c["heads"]] == ["Centre faces row", "Second TOI headline"]


def test_every_outlet_records_its_feed_terms():
    outlets = json.loads((Path(__file__).parent.parent / "outlets.json").read_text(encoding="utf-8"))
    for oid, o in outlets.items():
        t = o["terms"]
        assert t["status"] in ("ok", "personal-use-only", "unclear", "no-terms-found"), oid
        assert t["url"].startswith("https://") and t["checked"] and t["note"], oid
    assert outlets["toi"]["terms"]["status"] == "personal-use-only"


def test_the_page_gets_the_label_switch_default_and_which_topics_are_labelled(monkeypatch):
    d = {**_built(), "updated": "26 Dec, 3:30 pm", "n_read": 10, "n_up": 3, "down": [], "topics": ["India"], "repo": "r", "contact": "c",
         "gaps": [], "show_lean": True}
    page = build_site.page_data(d)
    assert page["labels_default"] is True and page["lean_topics"] == ["India", "Business"]
    monkeypatch.setattr(build_site, "LABELS_DEFAULT", False)
    page = build_site.page_data({**d, "show_lean": False})
    assert page["labels_default"] is False and page["lean_topics"] == []      # no labels at all: nothing says "not labelled yet"


def test_the_template_has_the_label_switch_and_no_saffron():
    html = (Path(__file__).parent.parent / "templates" / "compare.html").read_text(encoding="utf-8")
    assert 'id="f-labels"' in html and "Show experimental labels" in html and 'localStorage.setItem("show-labels"' in html
    assert "Not labelled yet" in html and "AI labelled " in html and "in the headline’s own wording (not a quote)" in html
    assert "#e76624" not in html.lower() and "#f47230" not in html.lower() and "outlet’s own words" not in html
    assert "innerHTML" not in html and "eval(" not in html and len(re.findall(r"<script>", html)) == 1


def test_a_paused_outlet_is_not_read_and_the_page_counts_the_rest():
    root = Path(__file__).parent.parent
    everyone = json.loads((root / "outlets.json").read_text(encoding="utf-8"))
    active = build_site.active_outlets()
    assert everyone["aljazeera"]["paused"] and "aljazeera" not in active
    assert set(active) == {oid for oid, o in everyone.items() if not o.get("paused")}
    html = (root / "templates" / "compare.html").read_text(encoding="utf-8")
    assert f"See how {len(active)} newspapers" in html and f"headlines of {len(active)} Indian" in html
