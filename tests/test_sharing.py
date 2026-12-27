"""Story links, share buttons, link previews and icons."""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import build_site

ROOT = Path(__file__).parent.parent
SITE = "https://newslens.aldenv.online/"


def outlet(oid):
    return {"id": oid, "name": oid.upper(), "side": "india", "kind": "paper", "partial": False, "down": False}


def story(title, oid="toi"):
    head = {"title": title, "url": f"https://{oid}.example/{len(title)}", "published": "2026-12-26T10:00:00+00:00", "outlet": oid}
    return {"topic": "India", "head": head, "by": oid.upper(), "n": 1, "abroad": 0, "latest": head["published"], "lean": None,
            "cells": [{"outlet": outlet(oid), "heads": [head]}]}


def built(*stories):
    return {"stories": list(stories), "outlets": [outlet("toi"), outlet("ht")], "updated": "26 Dec, 3:30 pm", "updated_iso": "2026-12-26T10:00:00+00:00",
            "hours": 36, "n_read": 2, "n_up": 2, "down": [], "topics": ["India"], "repo": "", "contact": "", "gaps": []}


def test_the_page_and_the_api_give_each_story_the_same_id():
    d = built(story("Centre faces row"), story("Rain floods Mumbai", "ht"), story("Centre faces row", "ht"))
    page = [s["id"] for s in build_site.page_data(d)["stories"]]
    api = [s["id"] for s in build_site.api_data(d)["stories"]]
    assert page == api
    assert len(set(page)) == 3                                      # the same headline twice still gets two ids
    assert all(re.fullmatch(r"[0-9a-f]{12}", i) for i in page)


def test_ids_come_from_the_headline_not_the_position():
    a, b = story("Centre faces row"), story("Rain floods Mumbai", "ht")
    first = build_site.page_data(built(a, b))["stories"]
    later = build_site.page_data(built(story("A new top story"), story("Rain floods Mumbai", "ht"), story("Centre faces row")))["stories"]
    assert {s["headline"]: s["id"] for s in first}.items() <= {s["headline"]: s["id"] for s in later}.items()


def test_api_first_then_page_still_agree():
    d = built(story("Centre faces row"), story("Centre faces row", "ht"))
    api = [s["id"] for s in build_site.api_data(d)["stories"]]
    fresh = built(story("Centre faces row"), story("Centre faces row", "ht"))
    assert [s["id"] for s in build_site.page_data(fresh)["stories"]] == api


def test_page_links_use_story_ids_and_old_numbered_links_still_open_a_story():
    page = (ROOT / "templates" / "compare.html").read_text(encoding="utf-8")
    assert 'PAGE_URL + "#" + s.id' in page
    assert "/^s(\\d+)$/" in page and "D.stories[+old[1] - 1]" in page
    assert "That story is no longer on the page. Stories stay about " in page
    assert '<div id="gone" role="status"></div>' in page


def test_the_page_script_stays_safe():
    page = (ROOT / "templates" / "compare.html").read_text(encoding="utf-8")
    assert "innerHTML" not in page and "eval(" not in page
    assert not re.search(r"<[^>]+\son[a-z]+\s*=", page)           # no inline event handlers
    assert len(re.findall(r"<script>", page)) == 1


def test_share_previews_point_at_files_the_site_serves():
    for name, url in (("compare.html", SITE), ("api.html", SITE + "api")):
        page = (ROOT / "templates" / name).read_text(encoding="utf-8")
        meta = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[a-z:_]+)" content="([^"]*)"', page))
        assert meta["og:url"] == url and f'<link rel="canonical" href="{url}">' in page
        assert meta["og:image"] == SITE + "og.png" and (meta["og:image:width"], meta["og:image:height"]) == ("1200", "630")
        assert meta["twitter:card"] == "summary_large_image" and meta["og:site_name"] == "India News Lens"
        assert {"og:title", "og:description", "og:type"} <= meta.keys()
        assert page.count('name="theme-color"') == 2
        for href in re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="/([^"]+)"', page):
            assert (ROOT / "static" / href).is_file(), href


def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_share_picture_and_icons_have_the_right_sizes():
    assert png_size(ROOT / "static" / "og.png") == (1200, 630)
    assert (ROOT / "static" / "og.png").stat().st_size < 300_000      # WhatsApp skips large preview pictures
    assert png_size(ROOT / "static" / "favicon-32.png") == (32, 32)
    assert png_size(ROOT / "static" / "apple-touch-icon.png") == (180, 180)
    assert (ROOT / "static" / "favicon.svg").read_text(encoding="utf-8").startswith("<svg")


def test_headers_let_the_page_show_its_own_icons_only():
    text = build_site.headers("<script>let a=1</script>")
    assert "img-src 'self';" in text and "default-src 'none'" in text


def test_robots_lets_link_previews_fetch_the_picture():
    rest = build_site.robots().split("User-agent: *")[1]
    assert "Disallow: /\n" not in rest and "og.png" not in rest
