import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import validate_lean as v


def test_alpha_is_one_for_full_agreement_and_matches_a_worked_example():
    assert v.alpha([("neutral", "neutral"), ("critical", "critical"), ("favourable", "favourable")]) == 1.0
    pairs = [("a", "a"), ("a", "b"), ("b", "b"), ("b", "b")]      # 3 a's and 5 b's, one disagreement: 1 - (2/8) / (30/56)
    assert abs(v.alpha(pairs) - (1 - (2 / 8) / (30 / 56))) < 1e-12


def test_the_budget_never_lets_requests_pass_the_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "CAP", 1.0)
    b = v.Budget(tmp_path / "spend.json")
    assert b.reserve(0.6) and not b.reserve(0.6)          # two requests in flight can't add up past the cap
    b.settle(0.6, 0.25, "opus")
    assert b.reserve(0.7) and json.loads((tmp_path / "spend.json").read_text())["total"] == 0.25
    assert v.Budget(tmp_path / "spend.json").state["total"] == 0.25      # spending carries over to the next run


def test_the_key_is_read_from_the_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text('OTHER=1\nexport OPENROUTER_API_KEY="sk-test"\n')
    assert v.api_key(env) == "sk-test"


def test_a_reason_counts_as_faithful_only_if_its_quote_is_in_the_headline():
    assert v.quoted('Quotes Shah: "ending Naxalism", a claimed success') == ["ending Naxalism"]
    assert v.plain("Ending Naxalism,") in v.plain("SSB played key role in ending Naxalism, tackling terrorism")
    assert v.quoted("Plain report; no words judge the government") == []


def test_the_second_wording_keeps_every_rule():
    for rule in ("Election results", "counts as the government only if", "Lieutenant Governors", "any other government",
                 "Sad events", "Happy events", "Passing on what one side says", "raid, arrest or case", "choose neutral"):
        assert rule in v.PROMPT_B
