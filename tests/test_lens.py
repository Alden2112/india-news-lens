import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agreement import CLASSES, compare
from collect import clean, key, merge, to_utc
from make_batch import blind
from match import matches, members, sample


def test_key_ignores_www_query_and_trailing_slash():
    assert key("https://www.ndtv.com/a/b?x=1") == key("https://ndtv.com/a/b/")


def test_dates_become_utc():
    assert to_utc("2026-12-17T05:30:00+05:30") == "2026-12-17T00:00:00+00:00"
    assert to_utc("not a date") is None


def test_merge_fills_gaps_but_keeps_first_headline():
    old = {"title": "first", "summary": "", "published": None}
    new = {"title": "second", "summary": "s", "published": "d"}
    assert merge(old, new) == {"title": "first", "summary": "s", "published": "d"}


def test_clean_strips_tags_and_caps_length():
    assert clean("<p>a  b</p>") == "a b"
    assert clean("x " * 80, 3) == "x x x…"


def test_blind_removes_outlet_names():
    assert blind("Deal signed | News18") == "Deal signed"
    assert blind("Deal: what it means | The Right Stand | N18") == "Deal: what it means"
    assert blind("DH Toon | Deal") == "Deal"
    assert blind("Arnab: Deal done") == "Deal done"
    assert blind("Deal | Above the Fold | Dec 16, 2026") == "Deal"
    assert not re.search("News18", blind("BREAKING: Deal | BREAKING | News18"))


def test_match_needs_every_pattern_and_respects_exclude():
    story = {"match": ["Gujarat", "gurdwara"], "exclude": "IPL"}
    assert matches(story, "Gujarat gurdwara razed")
    assert not matches(story, "Gujarat election")
    assert not matches(story, "Gujarat gurdwara IPL")


def test_match_ignores_case_except_marked_acronyms():
    story = {"match": [r"\b(?-i:US)\b", "trade"]}
    assert matches(story, "India-US Trade Deal")
    assert not matches(story, "Tell us about trade")


def test_members_drop_repeats_and_sample_is_capped_and_stable():
    rows = [{"id": str(i), "outlet": "a", "title": f"Deal {i // 2}", "published": f"{i:02}"} for i in range(12)]
    found = members([{"id": "s", "match": ["Deal"]}], rows)
    assert len(found["s"]["a"]) == 6
    assert len(sample(found)["s"]["a"]) == 3 and sample(found) == sample(found)


def _labels(truth, error, seed):
    rng = random.Random(seed)
    return {i: rng.choice(CLASSES) if rng.random() < error else v for i, v in truth.items()}


def test_agreement_passes_a_good_model_and_fails_a_random_one():
    truth = {f"h{i}": CLASSES[i % 3] for i in range(325)}
    humans = [_labels(truth, 0.25, s) for s in (1, 2, 3)]
    assert compare(humans, _labels(truth, 0.1, 9), rounds=200)["verdict"] == "PASS"
    assert compare(humans, _labels(truth, 1.0, 9), rounds=200)["verdict"] == "FAIL"


def test_agreement_needs_two_people():
    truth = {f"h{i}": CLASSES[i % 3] for i in range(325)}
    assert compare([truth], truth) is None
