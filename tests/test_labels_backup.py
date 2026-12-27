import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import labels_backup
import lean

NOW = datetime.now(timezone.utc)


def label(key, days_old=1, codebook=None, title="t"):
    return {"key": key, "title": title, "label": "neutral", "voice": "none", "why": "w", "model": "m",
            "codebook": codebook or lean.CODEBOOK, "at": (NOW - timedelta(days=days_old)).isoformat(timespec="seconds")}


class Reply:
    def __init__(self, status=200, body=b"", kind="application/gzip", data=None):
        self.status_code, self.content, self.headers, self.data = status, body, {"content-type": kind}, data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def json(self):
        return self.data


def saved(*rows):
    return Reply(body=labels_backup.pack({r["key"]: r for r in rows}))


NOTHING_SAVED = Reply(404, b'{"error":"No labels saved yet."}', "application/json")


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "data" / "lean.jsonl"
    monkeypatch.setattr(lean, "STORE", path)
    return path


def test_only_labels_lean_py_would_still_use_are_kept():
    rows = {r["key"]: r for r in (label("a"), label("old", days_old=lean.KEEP_DAYS + 1), label("rules", codebook="older"))}
    assert list(labels_backup.usable(rows)) == ["a"]


def test_restore_keeps_a_cached_file_that_already_has_everything(store):
    store.parent.mkdir()
    store.write_text(json.dumps(label("a", title="cached")) + "\n", encoding="utf-8")
    assert labels_backup.restore("token", get=lambda *a, **k: saved(label("a", title="saved"))) == 0
    assert lean.load()["a"]["title"] == "cached"


def test_restore_fills_in_when_the_cache_brought_back_labels_under_old_rules(store):
    # a failed run doesn't save the Actions cache, so the next run can get an older file back
    store.parent.mkdir()
    store.write_text(json.dumps(label("a", codebook="older")) + "\n", encoding="utf-8")
    assert labels_backup.restore("token", get=lambda *a, **k: saved(label("a"), label("b"))) == 2
    assert set(lean.load()) == {"a", "b"} and all(r["codebook"] == lean.CODEBOOK for r in lean.load().values())


def test_restore_brings_back_the_saved_labels(store):
    seen = {}

    def get(url, headers, timeout):
        seen.update(url=url, auth=headers["Authorization"])
        return saved(label("a"), label("b"), label("stale", days_old=30))

    assert labels_backup.restore("token", get=get) == 2
    assert set(lean.load()) == {"a", "b"}
    assert seen == {"url": "https://newslens.aldenv.online/api/admin/labels", "auth": "Bearer token"}


def test_restore_with_nothing_saved_writes_nothing(store):
    assert labels_backup.restore("token", get=lambda *a, **k: NOTHING_SAVED) == 0
    assert not store.exists()


def test_save_merges_with_the_saved_copy_so_it_never_shrinks(store):
    lean.save({"a": label("a", title="new"), "c": label("c")})
    sent = {}

    def put(url, data, timeout, headers):
        sent.update(rows=labels_backup.parse(gzip.decompress(data).decode()), kind=headers["Content-Type"])
        return Reply()

    assert labels_backup.save("token", get=lambda *a, **k: saved(label("a", title="old"), label("b")), put=put) == 3
    assert sent["kind"] == "application/gzip"
    assert {k: r["title"] for k, r in sent["rows"].items()} == {"a": "new", "b": "t", "c": "t"}


def test_save_works_before_anything_was_saved(store):
    lean.save({"a": label("a")})
    assert labels_backup.save("token", get=lambda *a, **k: NOTHING_SAVED, put=lambda *a, **k: Reply()) == 1


def test_save_stops_when_the_saved_copy_cannot_be_read(store):
    lean.save({"a": label("a")})
    with pytest.raises(requests.HTTPError):
        labels_backup.save("token", get=lambda *a, **k: Reply(500), put=lambda *a, **k: pytest.fail("would overwrite the copy"))


def test_the_workflow_uses_githubs_oidc_token(monkeypatch):
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://example.invalid/idtoken?api-version=2.0")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "request-token")
    asked = {}

    def get(url, params, timeout, headers):
        asked.update(params=params, auth=headers["Authorization"])
        return Reply(data={"value": "eyJ.jwt"})

    monkeypatch.setattr(labels_backup.requests, "get", get)
    assert labels_backup.credential() == "eyJ.jwt"
    assert asked == {"params": {"audience": "india-news-lens-labels"}, "auth": "bearer request-token"}


def test_save_waits_while_the_address_still_serves_the_previous_deploy(monkeypatch):
    import labels_backup
    from types import SimpleNamespace
    monkeypatch.setattr(labels_backup.time, "sleep", lambda s: None)
    answers = [SimpleNamespace(status_code=405, headers={}), SimpleNamespace(status_code=404, headers={"content-type": "text/html"}),
               SimpleNamespace(status_code=200, headers={"content-type": "application/json"})]
    calls = []
    def send(*a, **k):
        calls.append(1)
        return answers[len(calls) - 1]
    assert labels_backup.patient(send, "u").status_code == 200 and len(calls) == 3
