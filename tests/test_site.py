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
