"""Group headlines about the same story and write candidates to out/candidates.json.

Candidates are ranked by how many outlets ran them, so story choice follows
coverage rather than taste. A person then confirms the final list in stories.json.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding
from sklearn.cluster import AgglomerativeClustering
from sklearn.neighbors import NearestNeighbors

from collect import ROOT, load

WINDOW_HOURS = 48
NEAR = 0.80     # two headlines this similar are treated as possibly one story
TIGHT = 0.26    # average cosine distance allowed inside one story
CACHE = ROOT / "data" / "embeddings.npz"


def window(store, hours=WINDOW_HOURS, end=None):
    end = end or max(r["fetched"] for r in store.values())
    start = (datetime.fromisoformat(end) - timedelta(hours=hours)).astimezone(timezone.utc).isoformat()
    return [r for r in store.values() if r["published"] and r["published"] >= start and r["fetched"] <= end]


def embed(rows):
    known = {}
    if CACHE.exists():
        saved = np.load(CACHE)
        known = dict(zip(saved["ids"].tolist(), saved["vecs"]))
    todo = [r for r in rows if r["id"] not in known]
    if todo:
        model = TextEmbedding("BAAI/bge-small-en-v1.5")
        for r, v in zip(todo, model.embed([r["title"] for r in todo], batch_size=128)):
            known[r["id"]] = v / np.linalg.norm(v)
        np.savez_compressed(CACHE, ids=np.array(list(known)), vecs=np.array(list(known.values()), dtype="float32"))
    return np.array([known[r["id"]] for r in rows])


def components(vecs):
    """Link each headline to near neighbours; return connected groups."""
    dist, idx = NearestNeighbors(n_neighbors=min(40, len(vecs)), metric="cosine").fit(vecs).kneighbors(vecs)
    parent = list(range(len(vecs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (ds, js) in enumerate(zip(dist, idx)):
        for d, j in zip(ds, js):
            if 1 - d >= NEAR:
                parent[find(i)] = find(int(j))
    groups = {}
    for i in range(len(vecs)):
        groups.setdefault(find(i), []).append(i)
    return [g for g in groups.values() if len(g) > 1]


def split(group, vecs):
    labels = AgglomerativeClustering(n_clusters=None, distance_threshold=TIGHT, metric="cosine",
                                     linkage="average").fit_predict(vecs[group])
    out = {}
    for i, lab in zip(group, labels):
        out.setdefault(lab, []).append(i)
    return out.values()


def main():
    rows = window(load())
    vecs = embed(rows)
    stories = [s for g in components(vecs) for s in split(g, vecs)]
    result = []
    for s in stories:
        outlets = sorted({rows[i]["outlet"] for i in s})
        if len(outlets) >= 3:
            centre = vecs[s].mean(0)
            order = sorted(s, key=lambda i: -float(vecs[i] @ centre))
            result.append({"outlets": outlets, "articles": [rows[i]["id"] for i in order],
                           "headline": rows[order[0]]["title"]})
    result.sort(key=lambda c: (-len(c["outlets"]), -len(c["articles"])))
    (ROOT / "out").mkdir(exist_ok=True)
    Path(ROOT / "out" / "candidates.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} headlines in window, {len(result)} stories seen in 3+ outlets")
    for n, c in enumerate(result[:110]):
        print(f"{n:3} o={len(c['outlets']):2} a={len(c['articles']):3} {c['headline'][:120]}")


if __name__ == "__main__":
    main()
