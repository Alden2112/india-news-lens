import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import lean


class FakeClaude:
    """Answers like the API: 'win' headlines are favourable, 'fail' ones critical, the rest neutral."""

    def __init__(self, stop="end_turn"):
        self.calls, self.stop = [], stop
        self.messages = self
        self.beta = SimpleNamespace(messages=self)

    def create(self, **request):
        self.calls.append(request)
        lines = request["messages"][0]["content"].split("\n")[1:]
        pick = lambda t: "favourable" if "win" in t else "critical" if "fail" in t else "neutral"
        why = lambda t: '"win": a claimed success' if "win" in t else '"fail": a failure' if "fail" in t else "Plain report; no words judge the government"
        labels = [{"n": i, "label": pick(line), "voice": "outlet" if pick(line) != "neutral" else "none", "why": why(line)} for i, line in enumerate(lines, 1)]
        return SimpleNamespace(stop_reason=self.stop, model=request["model"], usage=SimpleNamespace(input_tokens=100, output_tokens=20),
                               content=[SimpleNamespace(type="text", text=json.dumps({"labels": labels}))])


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(lean, "STORE", tmp_path / "lean.jsonl")
    monkeypatch.setattr(lean, "OVERRIDES", tmp_path / "overrides.json")
    for name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "LEAN_RUN"):
        monkeypatch.delenv(name, raising=False)


def asker(fake):
    return lambda titles: lean.ask(fake, titles)


def story(topic, *titles):
    return {"topic": topic, "cells": [{"heads": [{"title": t, "outlet": f"o{i}"}]} for i, t in enumerate(titles)] + [{"heads": []}]}


def test_main_headlines_are_labelled_and_counted_per_story():
    s = story("India", "Big win for Centre", "Centre fails on jobs", "Rain in Delhi")
    shown = lean.label_stories([s], asker(FakeClaude()))
    assert s["lean"] == {"favourable": 1, "critical": 1, "neutral": 1}
    assert s["cells"][0]["heads"][0]["lean"]["label"] == "favourable"
    assert shown[lean.key("Centre fails on jobs")]["label"] == "critical"
    assert s["cells"][0]["heads"][0]["lean"]["why"] == '"win": a claimed success'
    assert s["cells"][2]["heads"][0]["lean"]["why"] == "Plain report; no words judge the government"


def test_a_headline_is_never_paid_for_twice():
    first, second = FakeClaude(), FakeClaude()
    lean.label_stories([story("India", "Big win for Centre")], asker(first))
    lean.label_stories([story("Business", "Big  WIN for centre")], asker(second))
    assert len(first.calls) == 1 and second.calls == []


def test_without_a_key_the_page_builds_unlabelled():
    s = story("India", "Big win for Centre")
    assert lean.label_stories([s]) == {} and s["lean"] is None


def test_world_stories_are_not_labelled():
    claude = FakeClaude()
    s = story("World", "Storm hits Cuba")
    lean.label_stories([s], asker(claude))
    assert claude.calls == [] and s["lean"] is None


def test_a_refused_batch_stays_unlabelled():
    s = story("India", "Big win for Centre")
    assert lean.label_stories([s], asker(FakeClaude(stop="refusal"))) == {}


def test_a_persons_correction_wins_and_is_marked():
    lean.OVERRIDES.write_text(json.dumps({lean.key("Big win for Centre"): {"label": "neutral", "voice": "none", "note": "plain report"}}))
    s = story("India", "Big win for Centre")
    shown = lean.label_stories([s], asker(FakeClaude()))
    assert s["cells"][0]["heads"][0]["lean"] == {"key": lean.key("Big win for Centre"), "label": "neutral", "voice": "none", "why": "plain report", "checked": True}
    assert shown[lean.key("Big win for Centre")]["model"] == "person"


def test_the_cost_guard_leaves_the_rest_for_next_run(monkeypatch):
    monkeypatch.setattr(lean, "MAX_PER_RUN", 2)
    s = story("India", "a win", "b fail", "c rain")
    lean.label_stories([s], asker(FakeClaude()))
    assert sum(1 for c in s["cells"] if c["heads"] and "lean" in c["heads"][0]) == 2


def test_labels_made_under_old_rules_are_redone():
    lean.STORE.write_text(json.dumps({"key": lean.key("Big win for Centre"), "title": "Big win for Centre", "label": "critical",
                                      "voice": "outlet", "model": "m", "codebook": "old", "at": "2099-01-01T00:00:00+00:00"}) + "\n")
    s = story("India", "Big win for Centre")
    lean.label_stories([s], asker(FakeClaude()))
    assert s["cells"][0]["heads"][0]["lean"]["label"] == "favourable"


def test_openrouter_answers_are_read_and_costed():
    sent = {}

    def post(url, **kw):
        sent.update(kw["json"])
        lines = kw["json"]["messages"][1]["content"].split("\n")[1:]
        labels = [{"n": i, "label": "critical" if "fail" in t else "neutral", "voice": "none", "why": "a very long reason " * 6} for i, t in enumerate(lines, 1)]
        body = {"model": "anthropic/claude-opus-5.5", "usage": {"prompt_tokens": 50, "completion_tokens": 9, "cost": 0.0012},
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"labels": labels})}}]}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    s = story("India", "Centre fails on jobs", "Rain in Delhi")
    lean.label_stories([s], lambda titles: lean.ask_openrouter(titles, "key", post))
    assert s["lean"] == {"favourable": 0, "critical": 1, "neutral": 1}
    assert sent["response_format"]["json_schema"]["strict"] and sent["reasoning"] == {"effort": "low"}
    why = s["cells"][0]["heads"][0]["lean"]["why"]
    assert why.endswith("…") and len(why.split()) <= 16      # a long reason is trimmed


def test_no_ai_is_used_unless_the_run_asks_for_it(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "key")
    monkeypatch.setattr(lean, "ask_openrouter", lambda *a, **k: pytest.fail("AI was called without LEAN_RUN=1"))
    s = story("India", "Big win for Centre")
    assert lean.label_stories([s]) == {} and s["lean"] is None


def test_a_reason_quotes_the_deciding_words_and_a_cut_quote_is_closed():
    assert lean.short('Quotes Shah: "ending Naxalism", a claimed government success.') == 'Quotes Shah: "ending Naxalism", a claimed government success'
    cut = lean.short('Quotes: "' + "word " * 20 + '" as praise')
    assert cut.endswith('…"') and cut.count('"') == 2 and len(cut.split()) == 16
    assert lean.short("Quotes \u201c" + "word " * 20 + "\u201d").endswith("…\u201d")
    assert lean.short('"setback": party news, ' + "not about the record " * 4) .endswith("…")


def test_the_rules_say_elections_and_party_news_are_neutral():
    assert "Elections and party politics are neutral" in lean.SYSTEM
    assert "A party is not the government" in lean.SYSTEM and "Lieutenant Governors" in lean.SYSTEM
    assert "If torn between neutral and a side, choose `neutral`" in lean.SYSTEM
    assert "double quotation marks" in lean.SYSTEM


def test_openrouter_can_be_asked_with_another_model_and_wording():
    sent = {}

    def post(url, **kw):
        sent.update(kw["json"])
        body = {"usage": {}, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"labels": [
            {"n": 1, "label": "neutral", "voice": "none", "why": "Plain report; no words judge the government"}]})}}]}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    got, model, _ = lean.ask_openrouter(["Rain in Delhi"], "key", post, model="anthropic/claude-haiku-5.5", system="other rules")
    assert sent["model"] == model == "anthropic/claude-haiku-5.5" and sent["messages"][0]["content"] == "other rules"
    assert got[0]["label"] == "neutral"
