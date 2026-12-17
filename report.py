"""Build out/report.html: what each outlet ran, how its headlines leaned, and who owns it."""
import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from jinja2 import Environment, FileSystemLoader

from agreement import load_model
from collect import ROOT, load
from make_batch import blind
from match import current

IST = timezone(timedelta(hours=5, minutes=30))
GROUPS = [("bjp", "BJP-led governments (Centre and states)"), ("other", "State governments run by other parties")]
MIN_HEADLINES = 8   # fewer than this and an outlet's bar is not drawn


def lean(stances):
    """Overall lean of one outlet's headlines on one story; None if none were labelled with confidence."""
    known = [s for s in stances if s != "unsure"]
    if not known:
        return "unsure" if stances else None
    score = (known.count("favourable") - known.count("critical")) / len(known)
    return "favourable" if score >= 0.5 else "critical" if score <= -0.5 else "neutral"


def labelled():
    """{story: {outlet: [headline dicts]}} using a stance only where both model passes agree."""
    read = lambda p: json.loads((ROOT / p).read_text(encoding="utf-8"))
    key, (a, b), store = read("data/key.json"), load_model(), load()
    out = {}
    for item, k in key.items():
        r, same = store[k["article"]], a[item]["stance"] == b[item]["stance"]
        out.setdefault(k["story"], {}).setdefault(k["outlet"], []).append({
            "title": blind(r["title"]), "url": r["url"], "published": r["published"],
            "stance": a[item]["stance"] if same else "unsure",
            "voice": a[item]["voice"] if same and a[item]["voice"] == b[item]["voice"] else "none"})
    return out


def build():
    outlets = json.loads((ROOT / "outlets.json").read_text(encoding="utf-8"))
    owners = json.loads((ROOT / "ownership.json").read_text(encoding="utf-8"))
    for oid, o in outlets.items():
        o["id"], o["owner"] = oid, owners["outlets"][oid]
        o["ads"] = owners["gov_print_ads"]["amounts_crore"].get(oid)
    stories, found = current(frozen=True)
    labels = labelled()
    for s in stories:
        s["group"] = "other" if s["level"] == "state-opposition" else "bjp"
        s["cells"] = []
        for oid, o in outlets.items():
            heads = sorted(labels.get(s["id"], {}).get(oid, []), key=lambda h: h["published"])
            total = len(found[s["id"]].get(oid, []))
            s["cells"].append({"outlet": o, "heads": heads, "total": total, "lean": lean([h["stance"] for h in heads])})
        s["ran"] = [c for c in s["cells"] if c["total"]]
        s["india"] = [c for c in s["ran"] if c["outlet"]["side"] == "india"]
        s["abroad"] = [c for c in s["ran"] if c["outlet"]["side"] == "international"]
    bars = {}
    for group, _ in GROUPS:
        bars[group] = []
        for oid, o in outlets.items():
            n = Counter(h["stance"] for s in stories if s["group"] == group for h in labels.get(s["id"], {}).get(oid, []))
            known = n["critical"] + n["neutral"] + n["favourable"]
            bars[group].append({"outlet": o, "n": known, "unsure": n["unsure"], "counts": n,
                                "pct": {k: 100 * n[k] / known for k in ("critical", "neutral", "favourable")} if known else None})
    heads = [h for by in labels.values() for hs in by.values() for h in hs]
    slanted = [h for h in heads if h["stance"] in ("critical", "favourable")]
    mark = ROOT / "data" / "window_end.txt"
    end = datetime.fromisoformat(mark.read_text() if mark.exists() else max(r["fetched"] for r in load().values())).astimezone(IST)
    return {
        "outlets": list(outlets.values()), "stories": stories, "groups": GROUPS, "bars": bars, "min_n": MIN_HEADLINES,
        "n_heads": len(heads), "n_unsure": sum(h["stance"] == "unsure" for h in heads),
        "stances": Counter(h["stance"] for h in heads), "voices": Counter(h["voice"] for h in slanted), "n_slanted": len(slanted),
        "start": f"{end - timedelta(hours=48):%d %b, %H:%M}", "end": f"{end:%d %b %Y, %H:%M} IST",
        "ads_period": owners["gov_print_ads"]["period"], "ads_source": owners["gov_print_ads"]["source"],
    }


def main():
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True, trim_blocks=True, lstrip_blocks=True)
    data = build()
    (ROOT / "out" / "report.html").write_text(env.get_template("report.html").render(**data), encoding="utf-8")
    print("out/report.html:", data["n_heads"], "headlines,", dict(data["stances"]), "voices", dict(data["voices"]))
    for group, _ in GROUPS:
        print(group)
        for b in data["bars"][group]:
            print(f"  {b['outlet']['id']:13} n={b['n']:3} unsure={b['unsure']:2} " + " ".join(f"{k}={b['counts'][k]}" for k in ("critical", "neutral", "favourable")))
    for s in data["stories"]:
        print(f"{s['id']:22} india {len(s['india']):2} abroad {len(s['abroad'])} | " + " ".join(f"{c['outlet']['id']}:{(c['lean'] or '-')[0]}" for c in s["ran"]))


if __name__ == "__main__":
    main()
