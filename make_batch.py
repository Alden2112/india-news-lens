"""Write the blind labelling set: shuffled headlines with no outlet name or link.

data/batch.json is what labellers (people or model) see. data/key.json maps each
item back to its article and must stay hidden from them.
"""
import json
import random
import re

from collect import ROOT, load
from match import current, sample

OUTLET_TAGS = re.compile(
    r"\s*\|\s*(?:CNN[- ])?(?:News\s?18|N18|The Right Stand|THF|The Hard Facts|Plain Speak|Business Matters|Arnab.s Special|Above the Fold|BRASS TACKS|Breaking News|BREAKING NEWS|BREAKING|Breaking|TN Politics|Number Theory)\b(?=\s*(?:\||$))"
    r"|^Arnab(?:.s Special on\b|:)\s*|\s*\|\s*\w{3} \d{1,2}, 20\d\d$"
    r"|^DH (?:Toon|Evening Brief)\s*\|\s*|^Watch:\s*|\s*\|\s*Explained$", re.I)


def blind(title):
    prev = None
    while prev != title:
        prev, title = title, OUTLET_TAGS.sub("", title).strip()
    return title


def build():
    stories, found = current()
    targets = {s["id"]: s["target"] for s in stories}
    rows = [(sid, o, r) for sid, by in sample(found).items() for o, rs in by.items() for r in rs]
    random.Random(11).shuffle(rows)
    batch, key = [], {}
    for n, (sid, outlet, r) in enumerate(rows, 1):
        item = f"h{n:03}"
        batch.append({"item": item, "government": targets[sid], "headline": blind(r["title"])})
        key[item] = {"story": sid, "outlet": outlet, "article": r["id"]}
    return batch, key


def carry_over(batch):
    """Keep model labels for headlines already labelled; return the items that still need one."""
    old = ROOT / "data" / "batch.json"
    if not old.exists():
        return batch
    before = {x["item"]: (x["government"], x["headline"]) for x in json.loads(old.read_text(encoding="utf-8"))}
    todo = {}
    for p in "ab":
        path = ROOT / "data" / f"labels_model_{p}.json"
        if not path.exists():
            return batch
        known = {before[i]: v for i, v in json.loads(path.read_text(encoding="utf-8")).items() if i in before}
        kept = {x["item"]: known[t] for x in batch if (t := (x["government"], x["headline"])) in known}
        path.write_text(json.dumps(kept, indent=0), encoding="utf-8")
        todo.update({x["item"]: x for x in batch if x["item"] not in kept})
    return list(todo.values())


if __name__ == "__main__":
    batch, key = build()
    todo = carry_over(batch)
    (ROOT / "data" / "todo.json").write_text(json.dumps(todo, ensure_ascii=False, indent=0), encoding="utf-8")
    for name, obj in (("batch", batch), ("key", key)):
        (ROOT / "data" / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=0), encoding="utf-8")
    (ROOT / "data" / "window_end.txt").write_text(max(r["fetched"] for r in load().values()))
    print(len(batch), "headlines in the set,", len(todo), "still need model labels (data/todo.json)")
