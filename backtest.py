"""Score the back test against the rules fixed in BACKTEST.md."""
import json

import numpy as np
from scipy.stats import chi2_contingency
from sklearn.metrics import cohen_kappa_score

from collect import ROOT

VALUE = {"favourable": 1, "neutral": 0, "critical": -1}
CLASSES = ["critical", "neutral", "favourable"]


def score(labels, rounds=4000, seed=1):
    """Average lean from -1 to +1, with a 95% range from resampling."""
    v = np.array([VALUE[x] for x in labels])
    means = np.random.default_rng(seed).choice(v, (rounds, len(v))).mean(1)
    return float(v.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def clear(s):
    """+1 or -1 when the whole 95% range is on one side of zero, else 0."""
    return 1 if s[1] > 0 else -1 if s[2] < 0 else 0


def load():
    read = lambda n: json.loads((ROOT / "data" / n).read_text(encoding="utf-8"))
    key, labels = read("bt_key.json"), {**read("bt_labels_1.json"), **read("bt_labels_2.json")}
    assert set(key) == set(labels), "labels and key don't match"
    title = {i: v["stance"] for i, v in read("labels_model_a.json").items()}
    cells, pairs = {}, []
    for i, k in key.items():
        if k["period"] == "check":
            pairs.append((title[k["item"]], labels[i]))
        else:
            cells.setdefault(k["outlet"], {}).setdefault(k["period"], []).append(labels[i])
    return cells, pairs


def evaluate():
    cells, pairs = load()
    result = {"kappa": float(cohen_kappa_score(*zip(*pairs), labels=CLASSES)), "same": sum(a == b for a, b in pairs), "pairs": len(pairs)}
    result["outlets"] = {o: {**{p: (*score(v), len(v)) for p, v in by.items()}, "all": (*score(sum(by.values(), [])), sum(map(len, by.values()))),
                             "counts": {c: sum(by.values(), []).count(c) for c in CLASSES}} for o, by in cells.items()}
    r = result["outlets"]
    both = [o for o in r if "early" in r[o] and "late" in r[o]]
    result["r"] = float(np.corrcoef([r[o]["early"][0] for o in both], [r[o]["late"][0] for o in both])[0, 1])
    result["flips"] = [o for o in both if clear(r[o]["early"]) * clear(r[o]["late"]) < 0]
    table = np.array([[r[o]["counts"][c] for c in CLASSES] for o in r])
    result["p"] = float(chi2_contingency(table).pvalue)
    result["tests"] = {
        "1 link text stands in for headline": result["kappa"] >= 0.6,
        "2 known outlets land where expected": all(r[o]["all"][1] > r["quint"]["all"][2] for o in ("opindia", "republic")),
        "3 scores are stable": result["r"] >= 0.7 and not result["flips"],
        "4 outlets differ by more than chance": result["p"] < 0.01}
    return result


if __name__ == "__main__":
    res = evaluate()
    print(f"link text vs headline: {res['same']} of {res['pairs']} the same, kappa {res['kappa']:.2f}")
    for o, x in sorted(res["outlets"].items(), key=lambda t: t[1]["all"][0]):
        print(f"{o:13} " + " ".join(f"{p} {x[p][0]:+.2f} ({x[p][1]:+.2f} to {x[p][2]:+.2f}, n={x[p][3]})" for p in ("early", "late", "all") if p in x), x["counts"])
    print(f"early vs late correlation {res['r']:.2f}, flips {res['flips']}, chi-square p {res['p']:.2g}")
    for name, ok in res["tests"].items():
        print("PASS" if ok else "FAIL", name)
    (ROOT / "data" / "bt_result.json").write_text(json.dumps(res), encoding="utf-8")
