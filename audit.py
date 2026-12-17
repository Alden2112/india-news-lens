"""List headlines that look like a story but were not matched, so stories.json can be fixed."""
import sys

from cluster import embed, window
from collect import load
from match import DIGEST, current

CLOSE = 0.80


def main():
    stories, found = current()
    rows = [r for r in window(load()) if not DIGEST.search(r["title"])]
    vecs, index = embed(rows), {r["id"]: n for n, r in enumerate(rows)}
    for s in stories:
        hit = [index[r["id"]] for rs in found[s["id"]].values() for r in rs]
        if not hit:
            continue
        titles = {rows[n]["title"].lower() for n in hit}
        best = (vecs @ vecs[hit].T).max(1)
        missed = [n for n in best.argsort()[::-1] if best[n] >= CLOSE and n not in hit and rows[n]["title"].lower() not in titles]
        print(f"## {s['id']}: {len(hit)} matched, {len(missed)} near misses")
        for n in missed[:int(sys.argv[1]) if len(sys.argv) > 1 else 15]:
            print(f"  {best[n]:.2f} {rows[n]['outlet']:12} {rows[n]['title'][:125]}")


if __name__ == "__main__":
    main()
