"""A daily alarm for the live page, run by .github/workflows/check.yml. It fails, so GitHub emails the owner, when

- the live page's headlines are more than 7 hours old, or
- fewer than 6 "Update the page" runs were started by workflow_dispatch in the past 24 hours. The Cloudflare timer
  (timer/) starts one every three hours, so fewer means it has stopped, usually because its GitHub token expired.

Standard library only. The workflow provides GITHUB_TOKEN and GITHUB_REPOSITORY.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

SITE = os.environ.get("SITE_URL") or "https://newslens.aldenv.online/"
WORKFLOW = "site.yml"
MAX_AGE = timedelta(hours=7)
MIN_RUNS = 6
DATA = re.compile(r'<script type="application/json" id="data">(.*?)</script>', re.S)


def when(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def updated(html):
    """When the page's headlines were gathered: updated_iso in its inline data."""
    m = DATA.search(html)
    if not m:
        raise ValueError("the page has no inline data")
    return when(json.loads(m[1])["updated_iso"])


def started(runs, now, hours=24):
    """How many of these workflow runs began in the past `hours`."""
    return sum(when(r["created_at"]) >= now - timedelta(hours=hours) for r in runs)


def problems(page_time, n_runs, now):
    found = []
    if page_time is not None and now - page_time > MAX_AGE:
        found.append(f"The live page's headlines are {(now - page_time) / timedelta(hours=1):.1f} hours old (limit {MAX_AGE / timedelta(hours=1):.0f}).")
    if n_runs is not None and n_runs < MIN_RUNS:
        found.append(f"Only {n_runs} runs of {WORKFLOW} were started by workflow_dispatch in the past 24 hours (expected at least {MIN_RUNS}). "
                     "The Cloudflare timer may have stopped: check its GitHub token (timer/README.md).")
    return found


def fetch(url, headers=None):
    with urlopen(Request(url, headers={"User-Agent": "india-news-lens-check", **(headers or {})}), timeout=60) as resp:
        return resp.read().decode("utf-8")


def main():
    now, found, page_time, n_runs = datetime.now(timezone.utc), [], None, None
    try:
        page_time = updated(fetch(SITE))
        print(f"Live page updated {page_time.isoformat()}")
    except Exception as err:        # the page being unreachable is itself worth an email
        found.append(f"Couldn't read {SITE}: {type(err).__name__}: {err}")
    since = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    url = (f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/workflows/{WORKFLOW}/runs"
           f"?event=workflow_dispatch&per_page=100&created=%3E%3D{since}")
    try:
        runs = json.loads(fetch(url, {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json",
                                      "X-GitHub-Api-Version": "2022-11-28"}))["workflow_runs"]
        n_runs = started(runs, now)
        print(f"{n_runs} runs started by workflow_dispatch in the past 24 hours")
    except Exception as err:
        found.append(f"Couldn't list the workflow's runs: {type(err).__name__}: {err}")
    found += problems(page_time, n_runs, now)
    for p in found:
        print(f"::error::{p}")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
