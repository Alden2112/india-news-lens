"""Keep a private copy of the AI lean labels, so a lost GitHub Actions cache doesn't mean paying for them again.

    python labels_backup.py restore   # bring data/lean.jsonl back from the saved copy, if the cache lost it
    python labels_backup.py save      # merge data/lean.jsonl into the saved copy

The copy is one gzipped row in the site's D1 database, behind /api/admin/labels (functions/api/admin/labels.js),
which the public can't read. The repository is public, so the labels aren't kept in git: that would publish every
headline and label in bulk. In the "Update the page" workflow this script proves who it is with GitHub's OIDC
token, so no secret is stored. Run by hand, it uses ADMIN_TOKEN (or REVIEW_TOKEN) from .env or the environment.
"""
import gzip
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

import lean
from api_keys import admin_token
from review_votes import SITE

URL = f"{SITE}/api/admin/labels"
AUDIENCE = "india-news-lens-labels"        # must match functions/api/admin/labels.js
MAX_BYTES = 1_900_000


def credential():
    """A GitHub OIDC token inside the workflow; the admin token elsewhere."""
    if os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"):
        r = requests.get(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"], params={"audience": AUDIENCE}, timeout=30,
                         headers={"Authorization": f"bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"})
        r.raise_for_status()
        return r.json()["value"]
    return admin_token()


def parse(text):
    return {r["key"]: r for r in map(json.loads, filter(str.strip, text.splitlines()))}


def usable(rows, now=None):
    """Only labels lean.py would still use: made under the current rules, in the past KEEP_DAYS days."""
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=lean.KEEP_DAYS)).isoformat()
    return {k: r for k, r in rows.items() if r.get("codebook") == lean.CODEBOOK and r.get("at", "") >= cutoff}


def pack(rows):
    return gzip.compress("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()).encode("utf-8"))


def patient(send, *args, tries=9, wait=15, **kw):
    """Send a request, waiting out the minute or two after a deploy when the site's address still serves the old version
    (which has no /api/admin/labels yet, so it answers 405 or a plain 404)."""
    for i in range(tries):
        try:
            r = send(*args, **kw)
        except requests.ConnectionError:
            if i == tries - 1:
                raise
        else:
            json_answer = r.headers.get("content-type", "").startswith("application/json")
            settling = r.status_code in (405, 502, 503, 504) or (r.status_code == 404 and not json_answer)
            if not settling or i == tries - 1:
                return r
        time.sleep(wait)


def download(secret, get=requests.get):
    """The saved labels, or {} when nothing has been saved yet."""
    r = patient(get, URL, headers={"Authorization": f"Bearer {secret}"}, timeout=60)
    if r.status_code == 404 and r.headers.get("content-type", "").startswith("application/json"):
        return {}
    r.raise_for_status()
    return parse(gzip.decompress(r.content).decode("utf-8"))


def restore(secret=None, get=requests.get):
    """Add the saved labels the cache didn't bring back. The cache can hold an older file (a failed run doesn't save
    the cache), so this always merges; labels already in the cache win."""
    local = usable(parse(lean.STORE.read_text(encoding="utf-8"))) if lean.STORE.exists() else {}
    saved = usable(download(secret or credential(), get))
    added = {k: r for k, r in saved.items() if k not in local}
    if added:
        lean.save({**saved, **local})
    print(f"labels: {len(local)} current labels came with the cache; restored {len(added)} more from the saved copy")
    return len(added)


def save(secret=None, get=requests.get, put=requests.put):
    secret = secret or credential()
    local = parse(lean.STORE.read_text(encoding="utf-8")) if lean.STORE.exists() else {}
    rows = usable({**download(secret, get), **local})       # merged, so a run that lost its cache can't shrink the copy
    if not rows:
        print("labels: nothing to save")
        return 0
    body = pack(rows)
    if len(body) > MAX_BYTES:
        raise RuntimeError(f"{len(body):,} bytes gzipped is more than the site can keep in one row")
    patient(put, URL, data=body, timeout=60, headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/gzip"}).raise_for_status()
    print(f"labels: saved {len(rows)} labels ({len(body):,} bytes gzipped)")
    return len(rows)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what not in ("restore", "save"):
        sys.exit(__doc__)
    try:
        restore() if what == "restore" else save()
    except Exception as err:           # never print the token: only the error's type and a short message
        message = f"labels: couldn't {what} the saved copy ({type(err).__name__}: {str(err)[:200]})"
        if what == "restore":          # the page can still be built; missing labels are made again on a labelling run
            print(f"::warning::{message}")
        else:
            sys.exit(f"::error::{message}")
