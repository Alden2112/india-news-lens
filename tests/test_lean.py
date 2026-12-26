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
        labels = [{"n": i, "label": pick(line), "voice": "outlet" if pick(line) != "neutral" else "none"} for i, line in enumerate(lines, 1)]
        return SimpleNamespace(stop_reason=self.stop, model=request["model"], usage=SimpleNamespace(input_tokens=100, output_tokens=20),
                               content=[SimpleNamespace(type="text", text=json.dumps({"labels": labels}))])


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(lean, "STORE", tmp_path / "lean.jsonl")
    monkeypatch.setattr(lean, "OVERRIDES", tmp_path / "overrides.json")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def story(topic, *titles):
    return {"topic": topic, "cells": [{"heads": [{"title": t, "outlet": f"o{i}"}]} for i, t in enumerate(titles)] + [{"heads": []}]}


def test_main_headlines_are_labelled_and_counted_per_story():
    s = story("India", "Big win for Centre", "Centre fails on jobs", "Rain in Delhi")
    shown = lean.label_stories([s], FakeClaude())
    assert s["lean"] == {"favourable": 1, "critical": 1, "neutral": 1}
    assert s["cells"][0]["heads"][0]["lean"]["label"] == "favourable"
    assert shown[lean.key("Centre fails on jobs")]["label"] == "critical"


def test_a_headline_is_never_paid_for_twice():
    first, second = FakeClaude(), FakeClaude()
    lean.label_stories([story("India", "Big win for Centre")], first)
    lean.label_stories([story("Business", "Big  WIN for centre")], second)
    assert len(first.calls) == 1 and second.calls == []


def test_without_a_key_the_page_builds_unlabelled():
    s = story("India", "Big win for Centre")
    assert lean.label_stories([s]) == {} and s["lean"] is None


def test_world_stories_are_not_labelled():
    claude = FakeClaude()
    s = story("World", "Storm hits Cuba")
    lean.label_stories([s], claude)
    assert claude.calls == [] and s["lean"] is None


def test_a_refused_batch_stays_unlabelled():
    s = story("India", "Big win for Centre")
    assert lean.label_stories([s], FakeClaude(stop="refusal")) == {}


def test_a_persons_correction_wins_and_is_marked():
    lean.OVERRIDES.write_text(json.dumps({lean.key("Big win for Centre"): {"label": "neutral", "voice": "none", "note": "plain report"}}))
    s = story("India", "Big win for Centre")
    shown = lean.label_stories([s], FakeClaude())
    assert s["cells"][0]["heads"][0]["lean"] == {"key": lean.key("Big win for Centre"), "label": "neutral", "voice": "none", "checked": True}
    assert shown[lean.key("Big win for Centre")]["model"] == "person"


def test_the_cost_guard_leaves_the_rest_for_next_run(monkeypatch):
    monkeypatch.setattr(lean, "MAX_PER_RUN", 2)
    s = story("India", "a win", "b fail", "c rain")
    lean.label_stories([s], FakeClaude())
    assert sum(1 for c in s["cells"] if c["heads"] and "lean" in c["heads"][0]) == 2


def test_labels_made_under_old_rules_are_redone():
    lean.STORE.write_text(json.dumps({"key": lean.key("Big win for Centre"), "title": "Big win for Centre", "label": "critical",
                                      "voice": "outlet", "model": "m", "codebook": "old", "at": "2099-01-01T00:00:00+00:00"}) + "\n")
    s = story("India", "Big win for Centre")
    lean.label_stories([s], FakeClaude())
    assert s["cells"][0]["heads"][0]["lean"]["label"] == "favourable"
