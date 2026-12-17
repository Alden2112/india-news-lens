"""Find every headline in the window that belongs to each story in stories.json."""
import json
import random
import re

from cluster import window
from collect import ROOT, load

DIGEST = re.compile(r"Evening Brief|Rush Hour|news wrap|[Mm]orning digest|Top news of the day|#shorts")  # round-ups and clip repeats
MAX_PER_OUTLET = 3  # headlines judged per outlet per story; picked at random when there are more


def matches(story, title):
    if DIGEST.search(title):
        return False
    if story.get("exclude") and re.search(story["exclude"], title, re.I):
        return False
    return all(re.search(p, title, re.I) for p in story["match"])


def members(stories, rows):
    """Return {story id: {outlet: [rows]}}; same-headline repeats from one outlet count once."""
    found = {}
    for s in stories:
        skip = set(s.get("not_ids", []))
        by_outlet = {}
        for r in sorted(rows, key=lambda r: (r["published"], r["id"])):
            if r["id"] in skip or not matches(s, r["title"]):
                continue
            mine = by_outlet.setdefault(r["outlet"], [])
            if r["title"].lower() not in {m["title"].lower() for m in mine}:
                mine.append(r)
        found[s["id"]] = by_outlet
    return found


def sample(found, seed=7):
    """Pick up to MAX_PER_OUTLET at random; each story and outlet has its own seed, so one change doesn't reshuffle the rest."""
    return {sid: {o: rows if len(rows) <= MAX_PER_OUTLET else random.Random(f"{seed}/{sid}/{o}").sample(rows, MAX_PER_OUTLET)
                  for o, rows in sorted(by.items())} for sid, by in found.items()}


def current(frozen=False):
    """Stories and their headlines. `frozen` uses the window the labelling set was made from, so later collection can't shift it."""
    stories = json.loads((ROOT / "stories.json").read_text(encoding="utf-8"))
    mark = ROOT / "data" / "window_end.txt"
    return stories, members(stories, window(load(), end=mark.read_text() if frozen and mark.exists() else None))


if __name__ == "__main__":
    stories, found = current()
    picked = sample(found)
    for s in stories:
        by = found[s["id"]]
        print(f"## {s['id']}: {len(by)} outlets, {sum(map(len, by.values()))} headlines, {sum(map(len, picked[s['id']].values()))} sampled")
    print("to label:", sum(len(v) for by in picked.values() for v in by.values()))
