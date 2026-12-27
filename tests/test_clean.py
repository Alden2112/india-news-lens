import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import collect
from collect import clean, repair


def test_stray_c1_bytes_after_a_quote_are_dropped():
    # as ThePrint's feed sent them: each curly quote followed by the rest of its own UTF-8 bytes
    assert clean("Cong holds \u2018\x80\x98dharna\u2019\x80\x99, alleges \u2018jungle raj\u2019") == "Cong holds ‘dharna’, alleges ‘jungle raj’"
    assert clean("L&T\u2019\x80\x99s chairman emeritus") == "L&T’s chairman emeritus"


def test_double_encoded_utf8_is_decoded():
    assert repair("Modiâ€™s visit â€” what â€œchangedâ€\x9d") == "Modi’s visit — what “changed”"
    assert repair("Modi\u00e2\u0080\u0099s visit") == "Modi’s visit"      # read as Latin-1 rather than Windows-1252
    assert repair("Â£5bn deal") == "£5bn deal"


def test_replacement_marks_become_apostrophes_only_where_that_is_clear():
    assert repair("Goyal\ufffds remarks") == "Goyal's remarks"
    assert repair("Dr. Doom\ufffd\ufffd\ufffds return, don\ufffdt panic") == "Dr. Doom's return, don't panic"
    assert clean("India \ufffd Pakistan talks") == "India Pakistan talks"
    assert repair("\ufffdjungle raj\ufffd") == "jungle raj"


def test_lone_c1_punctuation_from_windows_1252_is_mapped_and_other_controls_dropped():
    assert repair("Modi\x92s plan \x96 explained\x85") == "Modi’s plan – explained…"
    assert repair("budget\x81\x9d") == "budget"


def test_headlines_saved_before_the_fix_are_mended_when_loaded(tmp_path, monkeypatch):
    monkeypatch.setattr(collect, "ARTICLES", tmp_path / "articles.jsonl")
    row = {"id": "a1", "outlet": "theprint", "title": "L&T\u2019\x80\x99s chairman", "summary": "", "url": "https://x.in/a", "published": None, "fetched": "f"}
    collect.ARTICLES.write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert collect.load()["a1"]["title"] == "L&T’s chairman"


def test_good_text_is_left_alone():
    for text in ("Café, naïve, São Paulo, Zoë, € 5, 50°C, ©2026, Pâté, à la carte", "प्रधानमंत्री मोदी ने कहा",
                 "‘Quoted’ — “dashes” – and… ellipses", "Rs 5,000 crore: Sitharaman’s 2027 budget"):
        assert repair(text) == text
