"""Experimental headline lean: after reading a headline alone, does the central government look good, bad or neither?

Claude labels each headline once, using the rules in RUBRIC.md, and the labels are kept in data/lean.jsonl so a
headline is never paid for twice. Outlet names are stripped before labelling and every batch mixes outlets, so a
label can't depend on who wrote the headline. Nothing here scores or ranks an outlet.

A person can correct a label in lean_overrides.json; build_site.py shows those as checked by a person.
"""
import hashlib
import json
import os
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from collect import ROOT

MODEL = os.environ.get("LEAN_MODEL", "claude-opus-5-5")
GOVERNMENT = "the Government of India: the central government led by Prime Minister Narendra Modi and the BJP-led NDA"
TOPICS = ("India", "Business")          # stories where stance towards the central government is a fair question
BATCH = 40                              # headlines per request
MAX_PER_RUN = int(os.environ.get("LEAN_MAX", "800"))   # cost guard: anything left over is labelled next run
KEEP_DAYS = 7
STORE = ROOT / "data" / "lean.jsonl"
OVERRIDES = ROOT / "lean_overrides.json"
LABELS = ("favourable", "critical", "neutral")
VOICES = ("outlet", "quoted", "none")

SYSTEM = (ROOT / "RUBRIC.md").read_text(encoding="utf-8") + f"""

## Your task

Every item is about the same government: {GOVERNMENT}.
You get numbered headlines. Label each one with the rules above, and give its voice. Return every number exactly once.
"""
CODEBOOK = hashlib.sha1(SYSTEM.encode()).hexdigest()[:10]     # changes whenever the rules change, so old labels are redone

SCHEMA = {
    "type": "object",
    "properties": {"labels": {"type": "array", "items": {
        "type": "object",
        "properties": {"n": {"type": "integer"}, "label": {"type": "string", "enum": list(LABELS)},
                       "voice": {"type": "string", "enum": list(VOICES)}},
        "required": ["n", "label", "voice"], "additionalProperties": False}}},
    "required": ["labels"], "additionalProperties": False,
}


def key(title):
    """A short id for a headline, the same wherever the same words appear."""
    return hashlib.sha1(" ".join(title.lower().split()).encode()).hexdigest()[:16]


def ask(client, titles):
    """Label one batch. Returns {position: {"label", "voice"}}, the model that answered, and token usage."""
    numbered = "\n".join(f"{i}. {t}" for i, t in enumerate(titles, 1))
    request = dict(model=MODEL, max_tokens=8000, system=SYSTEM,
                   output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                   messages=[{"role": "user", "content": f"Headlines:\n{numbered}"}])
    if MODEL.startswith(("claude-opus", "claude-sonnet", "claude-fable")):
        # if the model declines a batch (some headlines are about violence), another model answers instead
        resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **request)
    else:
        resp = client.messages.create(**request)
    usage = (resp.usage.input_tokens, resp.usage.output_tokens)
    if resp.stop_reason != "end_turn":           # refused or cut off: leave these unlabelled
        print(f"lean: a batch stopped with {resp.stop_reason}; skipped")
        return {}, resp.model, usage
    data = json.loads(next(b.text for b in resp.content if b.type == "text"))
    out = {x["n"] - 1: x for x in data["labels"] if 1 <= x["n"] <= len(titles)}
    return out, resp.model, usage


def load():
    if not STORE.exists():
        return {}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
    with STORE.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    return {r["key"]: r for r in rows if r["codebook"] == CODEBOOK and r["at"] >= cutoff}


def save(store):
    STORE.parent.mkdir(exist_ok=True)
    with STORE.open("w", encoding="utf-8") as f:
        for r in store.values():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def label_missing(titles, store, client):
    """Label the titles not yet in the store, in shuffled batches. Stops early, keeping what it has, if the API fails."""
    import anthropic
    todo = titles[:MAX_PER_RUN]
    random.Random(len(todo)).shuffle(todo)
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    now, spent = datetime.now(timezone.utc).isoformat(timespec="seconds"), [0, 0]

    def run(batch):
        try:
            return batch, ask(client, batch)
        except (anthropic.APIStatusError, anthropic.APIConnectionError, json.JSONDecodeError, StopIteration) as err:
            print(f"lean: a batch failed ({type(err).__name__}: {str(err)[:120]}); it will be retried next run")
            return batch, None

    with ThreadPoolExecutor(4) as pool:
        for batch, answer in pool.map(run, batches):
            if not answer:
                continue
            got, model, usage = answer
            spent[0] += usage[0]
            spent[1] += usage[1]
            for i, x in got.items():
                store[key(batch[i])] = {"key": key(batch[i]), "title": batch[i], "label": x["label"], "voice": x["voice"],
                                        "model": model, "codebook": CODEBOOK, "at": now}
    print(f"lean: labelled {sum(1 for t in todo if key(t) in store)} of {len(todo)} new headlines "
          f"({spent[0]:,} input and {spent[1]:,} output tokens)")


def label_stories(stories, client=None):
    """Attach a lean label to each outlet's main headline in India and Business stories, and count them per story.

    Returns the labels shown, for public/lean.json, which the vote endpoint checks votes against.
    """
    store = load()
    leads = [(s, c) for s in stories if s["topic"] in TOPICS for c in s["cells"] if c["heads"]]
    titles = list(dict.fromkeys(c["heads"][0]["title"] for _, c in leads))     # widest stories first
    missing = [t for t in titles if key(t) not in store]
    if missing:
        if client is None and os.environ.get("ANTHROPIC_API_KEY"):
            import anthropic
            client = anthropic.Anthropic()
        if client is None:
            print(f"lean: no ANTHROPIC_API_KEY, so {len(missing)} headlines stay unlabelled")
        else:
            label_missing(missing, store, client)
            save(store)

    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    shown = {}
    for s, c in leads:
        head = c["heads"][0]
        k = key(head["title"])
        found = overrides.get(k) or store.get(k)
        if not found:
            continue
        head["lean"] = {"key": k, "label": found["label"], "voice": found["voice"], "checked": k in overrides}
        shown[k] = {"label": found["label"], "voice": found["voice"], "outlet": head["outlet"], "title": head["title"],
                    "model": "person" if k in overrides else found["model"], "codebook": CODEBOOK}
    for s in stories:
        counts = Counter(c["heads"][0]["lean"]["label"] for c in s["cells"] if c["heads"] and "lean" in c["heads"][0])
        s["lean"] = {label: counts[label] for label in LABELS} if counts else None
    return shown
