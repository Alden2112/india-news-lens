"""Manual review of readers' votes on the experimental lean labels.

    python review_votes.py                      # list the labels readers dispute most
    python review_votes.py --min 3 --share 0.5  # looser: at least 3 votes, at least half disagreeing
    python review_votes.py --fix KEY LABEL VOICE "why"   # record a person's correction in lean_overrides.json

Needs REVIEW_TOKEN (the same value as the secret in the Cloudflare Pages project), in .env or the environment.
Votes are a reason to look again, not an answer: people on every side tend to see neutral headlines as biased
against them, and groups can vote together. Read the headline against RUBRIC.md before changing anything.
"""
import argparse
import json
import os
import sys
from datetime import date

import requests

from collect import ROOT
from lean import CODEBOOK, LABELS, OVERRIDES, VOICES, load

SITE = "https://newslens.aldenv.online"


def token():
    if os.environ.get("REVIEW_TOKEN"):
        return os.environ["REVIEW_TOKEN"]
    env = ROOT / ".env"
    pairs = dict(line.strip().split("=", 1) for line in env.read_text(encoding="utf-8").splitlines() if "=" in line) if env.exists() else {}
    return pairs.get("REVIEW_TOKEN", "").strip()


def fix(key, label, voice, why):
    if label not in LABELS or voice not in VOICES:
        sys.exit(f"label must be one of {LABELS}, voice one of {VOICES}")
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    # Kept so /corrections can list the fix with its headline after the headline has left the page and the label store.
    page = ROOT / "public" / "private" / "lean.json"
    seen = json.loads(page.read_text(encoding="utf-8")).get(key, {}) if page.exists() else {}
    made = load().get(key, {})
    was = overrides[key]["label"] if key in overrides else made.get("label")
    found = {"title": seen.get("title") or made.get("title"), "outlet": seen.get("outlet"), "was": was}
    overrides[key] = {"label": label, "voice": voice, "note": why, "date": date.today().isoformat()} | {k: v for k, v in found.items() if v}
    OVERRIDES.write_text(json.dumps(overrides, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Saved. Commit lean_overrides.json and the next update shows this label as checked by a person.")


def review(min_votes, share):
    secret = token()
    if not secret:
        sys.exit("Set REVIEW_TOKEN in .env first.")
    rows = requests.get(f"{SITE}/api/summary", headers={"Authorization": f"Bearer {secret}"}, timeout=30)
    rows.raise_for_status()
    rows = rows.json()
    titles = {k: v["title"] for k, v in load().items()} | {r["h"]: r["title"] for r in rows if r.get("title")}
    outlets = {r["h"]: r["outlet"] for r in rows if r.get("outlet")}
    print(f"{len(rows)} labels have votes, {sum(r['votes'] for r in rows)} votes in all.")
    hot = [r for r in rows if r["votes"] >= min_votes and r["disagree"] / r["votes"] >= share]
    print(f"{len(hot)} labels with at least {min_votes} votes and at least {share:.0%} disagreeing:\n")
    for r in hot:
        wanted = {x: r[f"to_{x}"] for x in LABELS if r[f"to_{x}"]}
        old = "" if r["codebook"] == CODEBOOK else " (labelled under older rules)"
        print(f"{r['disagree']}/{r['votes']} disagree  {r['label']} ({r['voice']}){old}  readers suggest {wanted or 'nothing'}")
        print(f"   {outlets.get(r['h'], '?')}: {titles.get(r['h'], '(headline no longer on the page)')}")
        print(f"   key {r['h']}\n")
    if hot:
        print('To correct one: python review_votes.py --fix KEY LABEL VOICE "why, citing RUBRIC.md"')


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=int, default=5)
    ap.add_argument("--share", type=float, default=0.6)
    ap.add_argument("--fix", nargs=4, metavar=("KEY", "LABEL", "VOICE", "WHY"))
    a = ap.parse_args()
    fix(*a.fix) if a.fix else review(a.min, a.share)
