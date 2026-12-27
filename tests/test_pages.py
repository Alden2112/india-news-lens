"""The plain pages (/about, /methodology, /corrections, /privacy, /terms, /contact) and the GitHub issue forms."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import build_site
import lean
import review_votes

OUTLETS = [{"id": "toi", "name": "Times of India", "side": "india"}, {"id": "ndtv", "name": "NDTV", "side": "india"},
           {"id": "bbc", "name": "BBC", "side": "international"}]


def sample_override():
    return {
        "aaaa000000000001": {"label": "neutral", "voice": "none", "note": "Plain report of the vote count (rule 1)", "date": "2026-12-20",
                             "title": "Centre's farm bill passes amid walkout", "outlet": "toi", "was": "critical"},
        "aaaa000000000002": {"label": "critical", "voice": "quoted", "note": "Passes on the opposition's attack (rule 3)", "date": "2026-12-24"},
    }


@pytest.fixture
def site(tmp_path, monkeypatch):
    """Render the pages into tmp_path from a sample override and label store, the way main() does."""
    def render(overrides, shown=None, **settings):
        for name, value in settings.items():
            monkeypatch.setattr(build_site, name, value)
        monkeypatch.setattr(lean, "OVERRIDES", tmp_path / "lean_overrides.json")
        monkeypatch.setattr(lean, "STORE", tmp_path / "lean.jsonl")
        (tmp_path / "lean_overrides.json").write_text(json.dumps(overrides), encoding="utf-8")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        made = {"key": "aaaa000000000002", "title": "Opposition slams PM over deal", "label": "neutral", "voice": "none", "why": "Plain report",
                "model": "anthropic/claude-opus-5.5", "codebook": lean.CODEBOOK, "at": now}
        (tmp_path / "lean.jsonl").write_text(json.dumps(made) + "\n", encoding="utf-8")
        shown = shown if shown is not None else {"aaaa000000000002": {"label": "critical", "voice": "quoted", "why": "x", "outlet": "ndtv",
                                                                      "title": "Opposition slams PM over deal", "model": "person", "codebook": lean.CODEBOOK},
                                                 "bbbb000000000003": {"label": "neutral", "voice": "none", "why": "y", "outlet": "bbc", "title": "t",
                                                                      "model": "anthropic/claude-opus-5.5", "codebook": lean.CODEBOOK}}
        out = tmp_path / "public"
        out.mkdir(exist_ok=True)
        env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True, trim_blocks=True, lstrip_blocks=True)
        build_site.write_pages(env, out, {"outlets": OUTLETS, "lean_shown": shown})
        return {name: (out / f"{name}.html").read_text(encoding="utf-8") for name in build_site.PAGES}
    return render


def test_corrections_are_listed_newest_first_with_headline_outlet_and_old_label():
    store = {"aaaa000000000002": {"title": "Opposition slams PM over deal", "label": "neutral"}}
    shown = {"aaaa000000000002": {"title": "Opposition slams PM over deal", "outlet": "ndtv"}}
    rows = build_site.corrections(sample_override(), store, shown, {o["id"]: o["name"] for o in OUTLETS})
    assert [r["date"] for r in rows] == ["2026-12-24", "2026-12-20"]
    newest, older = rows
    assert (newest["headline"], newest["outlet"], newest["was"], newest["label"]) == ("Opposition slams PM over deal", "NDTV", "neutral", "critical")
    assert (older["headline"], older["outlet"], older["was"], older["label"]) == ("Centre's farm bill passes amid walkout", "Times of India", "critical", "neutral")
    assert older["day"] == "20 Dec 2026"


def test_a_correction_with_nothing_else_known_still_shows():
    rows = build_site.corrections({"cccc000000000004": {"label": "neutral", "voice": "none", "note": "n", "date": "2026-12-01"}}, {}, {}, {})
    assert rows[0]["headline"] is None and rows[0]["outlet"] is None and rows[0]["was"] is None and rows[0]["label"] == "neutral"


def test_corrections_page_shows_each_fix(site):
    page = site(sample_override())["corrections"]
    assert page.index("Opposition slams PM over deal") < page.index("Centre&#39;s farm bill passes amid walkout")
    assert "Label changed from <strong>neutral</strong> to <strong>critical</strong>" in page
    assert "Label changed from <strong>critical</strong> to <strong>neutral</strong>" in page
    assert '<time datetime="2026-12-20">20 Dec 2026</time> · Times of India' in page
    assert "Reviewer's note: Plain report of the vote count (rule 1)" in page
    assert "No corrections yet" not in page


def test_corrections_page_has_a_kind_empty_state(site):
    page = site({})["corrections"]
    assert "No corrections yet" in page and "<ol" not in page


def test_pages_need_no_script_and_have_landmarks(site):
    for name, html in site({}).items():
        assert "<script" not in html.lower(), name
        assert '<html lang="en">' in html and 'href="#main"' in html and '<main id="main"' in html, name
        assert "<header" in html and "<footer" in html and '<nav aria-label="About this site">' in html, name
        assert html.count("<h1>") == 1, name
        assert f'href="/{name}" aria-current="page"' in html, name
        assert not [h for h in re.findall(r'href="(/[^"#]*)', html) if h.endswith(".html")], name     # Cloudflare serves /about, not /about.html


def test_operator_and_email_show_only_when_set(site):
    pages = site({})
    assert "an individual, non-commercial, open-source project" in pages["about"] and "run by" not in pages["about"]
    assert "mailto:" not in pages["contact"] and "mailto:" not in pages["privacy"]
    pages = site({}, OPERATOR="A. Person", CONTACT_EMAIL="lens@example.org")
    assert "It is run by A. Person: an individual, non-commercial, open-source project." in pages["about"]
    assert 'href="mailto:lens@example.org"' in pages["contact"] and 'href="mailto:lens@example.org"' in pages["privacy"]


def test_contact_promises_the_grievance_times(site):
    assert "We aim to acknowledge within 24 hours and decide within 15 days." in site({})["contact"]


def test_methodology_names_the_model_that_made_the_labels_and_links_validation(site):
    page = site({})["methodology"]
    assert "<code>anthropic/claude-opus-5.5</code> (through OpenRouter)" in page and "person" not in re.findall(r"<code>(.*?)</code>", page)
    assert f"<code>{lean.EFFORT}</code>" in page
    assert 'Test results: see <a href="https://github.com/Alden2112/india-news-lens/blob/main/VALIDATION.md">VALIDATION.md</a>' in page
    assert "/blob/main/RUBRIC.md" in page


def test_privacy_page_lists_what_the_device_keeps(site):
    page = site({})["privacy"]
    for text in build_site.DEVICE_STORAGE.values():
        assert text.replace("'", "&#39;") in page
    assert "Digital Personal Data Protection Act, 2023" in page and "https://www.cloudflare.com/privacypolicy/" in page


def test_privacy_page_covers_everything_the_front_page_stores_on_the_device():
    script = (ROOT / "templates" / "compare.html").read_text(encoding="utf-8")
    calls = script.count("localStorage.setItem(")
    prefixes = re.findall(r"localStorage\.setItem\(\s*([\"'])(.*?)\1", script)
    assert len(prefixes) == calls, "a localStorage key that isn't a plain string: describe it in build_site.DEVICE_STORAGE"
    assert {p for _, p in prefixes} == set(build_site.DEVICE_STORAGE), "update build_site.DEVICE_STORAGE, which /privacy shows"


def contrast(a, b):
    def lum(hex_colour):
        rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_page_colours_meet_wcag_aa_contrast_in_light_and_dark():
    css = (ROOT / "templates" / "pages" / "base.html").read_text(encoding="utf-8")
    light, dark = css.split("@media (prefers-color-scheme:dark)")
    for block in (light, dark):
        c = dict(re.findall(r"--(\w+):(#[0-9a-fA-F]{6})", block))
        for text in ("ink", "soft", "link"):
            for ground in ("bg", "card"):
                assert contrast(c[text], c[ground]) >= 4.5, (text, ground, block[:40])
        assert contrast(c["link"], c["bg"]) >= 3       # the focus outline


def test_both_footers_link_every_page():
    for template in ("compare.html", "api.html"):
        html = (ROOT / "templates" / template).read_text(encoding="utf-8")
        for name in build_site.PAGES:
            assert f'href="/{name}"' in html, (template, name)


def test_issue_forms_turn_off_blank_issues_and_warn_about_personal_details():
    yaml = pytest.importorskip("yaml")
    folder = ROOT / ".github" / "ISSUE_TEMPLATE"
    assert yaml.safe_load((folder / "config.yml").read_text(encoding="utf-8"))["blank_issues_enabled"] is False
    forms = {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in folder.glob("*.yml") if p.stem != "config"}
    assert set(forms) == {"mistake", "grievance", "api-key"}
    for name, form in forms.items():
        assert form["name"] and form["description"] and form["body"], name
        ids = [item["id"] for item in form["body"] if "id" in item]
        assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[A-Za-z0-9_-]+", i) for i in ids), name
        assert any(item["type"] != "markdown" and item.get("validations", {}).get("required") for item in form["body"]), name
    warning = forms["api-key"]["body"][0]
    assert warning["type"] == "markdown" and "Don't post an email address" in warning["attributes"]["value"]
    assert "24 hours" in forms["grievance"]["body"][0]["attributes"]["value"]


def test_a_fix_records_the_headline_outlet_and_old_label(tmp_path, monkeypatch):
    monkeypatch.setattr(review_votes, "ROOT", tmp_path)
    monkeypatch.setattr(review_votes, "OVERRIDES", tmp_path / "lean_overrides.json")
    monkeypatch.setattr(review_votes, "load", lambda: {"aaaa000000000001": {"title": "Centre's farm bill passes amid walkout", "label": "critical"}})
    (tmp_path / "public" / "private").mkdir(parents=True)
    (tmp_path / "public" / "private" / "lean.json").write_text(json.dumps({"aaaa000000000001": {"title": "Centre's farm bill passes amid walkout", "outlet": "toi"}}))
    review_votes.fix("aaaa000000000001", "neutral", "none", "Plain report (rule 1)")
    saved = json.loads((tmp_path / "lean_overrides.json").read_text(encoding="utf-8"))["aaaa000000000001"]
    assert saved["label"] == "neutral" and saved["was"] == "critical" and saved["outlet"] == "toi"
    assert saved["title"] == "Centre's farm bill passes amid walkout" and saved["note"] == "Plain report (rule 1)"
    review_votes.fix("aaaa000000000001", "favourable", "outlet", "Second look")
    assert json.loads((tmp_path / "lean_overrides.json").read_text(encoding="utf-8"))["aaaa000000000001"]["was"] == "neutral"
