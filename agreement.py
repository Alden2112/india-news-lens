"""Compare people's labels with each other and with the model's.

Put the files people send back in labels/. The test passes if the model agrees with
people about as well as people agree with each other.
"""
import hashlib
import json
from itertools import combinations

import numpy as np
from sklearn.metrics import cohen_kappa_score

from collect import ROOT

MARGIN = 0.05      # the model may trail people by this much kappa and still pass
MIN_SHARED = 50    # ignore pairs who labelled fewer headlines in common than this
CLASSES = ["critical", "neutral", "favourable"]


def kappa(a, b, items):
    x, y = [a[i] for i in items], [b[i] for i in items]
    return 1.0 if x == y else float(cohen_kappa_score(x, y, labels=CLASSES))


def mean_kappa(pairs, pool=None):
    """Average kappa over pairs, optionally on a resampled list of items."""
    values = []
    for a, b in pairs:
        items = [i for i in (pool if pool is not None else a) if i in a and i in b]
        if pool is not None or len(items) >= MIN_SHARED:
            values.append(kappa(a, b, items))
    return float(np.nanmean(values)) if values else None


def compare(humans, model, rounds=1000, seed=1):
    people = [(a, b) for a, b in combinations(humans, 2) if len(a.keys() & b.keys()) >= MIN_SHARED]
    versus = [(h, model) for h in humans if len(h.keys() & model.keys()) >= MIN_SHARED]
    if not people or not versus:
        return None
    hh, hm = mean_kappa(people), mean_kappa(versus)
    items, rng = sorted(model), np.random.default_rng(seed)
    gaps = []
    for _ in range(rounds):
        pool = rng.choice(items, len(items)).tolist()
        gaps.append(mean_kappa(versus, pool) - mean_kappa(people, pool))
    low, high = np.nanpercentile(gaps, [2.5, 97.5])
    verdict = "PASS" if low >= -MARGIN else "FAIL" if high < -MARGIN else "UNCLEAR, add labellers or headlines"
    return {"people_vs_people": hh, "model_vs_people": hm, "gap_95": (float(low), float(high)), "verdict": verdict}


def load_model():
    """The two model passes, and the single label used in the report (None when they differ)."""
    a, b = (json.loads((ROOT / "data" / f"labels_model_{p}.json").read_text(encoding="utf-8")) for p in "ab")
    return a, b


def batch_version():
    return hashlib.sha1((ROOT / "data" / "batch.json").read_text(encoding="utf-8").encode()).hexdigest()[:8]


def main():
    a, b = ({i: v["stance"] for i, v in m.items()} for m in load_model())
    print(f"model pass A vs B: agree on {sum(a[i] == b[i] for i in a)} of {len(a)}, kappa {kappa(a, b, list(a)):.2f}")
    version, humans = batch_version(), []
    for f in sorted((ROOT / "labels").glob("*.json")):
        h = json.loads(f.read_text(encoding="utf-8"))
        if h["version"] != version:
            print(f"{f.name}: SKIPPED, made for set {h['version']} but the current set is {version}")
            continue
        humans.append(h)
        print(f"{f.name}: {h['lean']}, {len(h['labels'])} labels")
    result = compare([h["labels"] for h in humans], a)
    if not result:
        print(f"Need at least two people with {MIN_SHARED}+ headlines in common before the model can be judged.")
        return
    print(f"people vs people: kappa {result['people_vs_people']:.2f}\nmodel vs people:  kappa {result['model_vs_people']:.2f}")
    print("gap, 95% range: {:+.2f} to {:+.2f}".format(*result["gap_95"]))
    print("VERDICT:", result["verdict"])


if __name__ == "__main__":
    main()
