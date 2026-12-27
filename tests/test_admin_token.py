import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import api_keys
import review_votes


def setup(monkeypatch, tmp_path, env_file="", **environ):
    monkeypatch.setattr(review_votes, "ROOT", tmp_path)
    (tmp_path / ".env").write_text(env_file, encoding="utf-8")
    for name in ("ADMIN_TOKEN", "REVIEW_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environ.items():
        monkeypatch.setenv(name, value)


def test_admin_token_comes_first(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, "REVIEW_TOKEN=review\nADMIN_TOKEN=admin\n")
    assert api_keys.admin_token() == "admin"
    setup(monkeypatch, tmp_path, "ADMIN_TOKEN=from-file\n", REVIEW_TOKEN="review", ADMIN_TOKEN="from-env")
    assert api_keys.admin_token() == "from-env"


def test_review_token_is_used_when_there_is_no_admin_token(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, "REVIEW_TOKEN=review\n")
    assert api_keys.admin_token() == "review"
    setup(monkeypatch, tmp_path, "", REVIEW_TOKEN="env-review")
    assert api_keys.admin_token() == "env-review"
    setup(monkeypatch, tmp_path)
    assert api_keys.admin_token() == ""


def test_vote_review_still_reads_only_the_review_token(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, "ADMIN_TOKEN=admin\nREVIEW_TOKEN=review\n")
    assert review_votes.token() == "review"
