"""Experimental headline lean: after reading a headline alone, does the central government look good, bad or neither?

Claude labels each headline once, using the rules in RUBRIC.md, and the labels are kept in data/lean.jsonl so a
headline is never paid for twice. Outlet names are stripped before labelling and every batch mixes outlets, so a
label can't depend on who wrote the headline. Nothing here scores or ranks an outlet.

It calls Claude through OpenRouter when OPENROUTER_API_KEY is set, otherwise through Anthropic's API when
ANTHROPIC_API_KEY is set. With neither, nothing is labelled and the page still builds. Labelling only happens
when an update is run with LEAN_RUN=1; visitors never trigger it.

A person can correct a label in lean_overrides.json; build_site.py shows those as checked by a person.
"""
import hashlib
import json
import os
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

from collect import ROOT

PROVIDER = "openrouter" if os.environ.get("OPENROUTER_API_KEY") else "anthropic"
MODEL = os.environ.get("LEAN_MODEL") or ("anthropic/claude-opus-5.5" if PROVIDER == "openrouter" else "claude-opus-5-5")
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
EFFORT = os.environ.get("LEAN_EFFORT", "low")   # how much the model thinks first: low, medium or high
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
For each, also give `why`: one short phrase, at most 16 words. Quote, in double quotation marks, the headline's
exact words that decided the label, and say what they do, for example `Quotes Shah: "ending Naxalism", a claimed
government success` or `"setback for AAP": party news, not the government's record`. When no words judge the
government, say so, for example `Plain report; no words judge the government`. Never name or guess the outlet.
"""
CODEBOOK = hashlib.sha1(SYSTEM.encode()).hexdigest()[:10]     # changes whenever the rules change, so old labels are redone

SCHEMA = {
    "type": "object",
    "properties": {"labels": {"type": "array", "items": {
        "type": "object",
        "properties": {"n": {"type": "integer"}, "label": {"type": "string", "enum": list(LABELS)},
                       "voice": {"type": "string", "enum": list(VOICES)}, "why": {"type": "string"}},
        "required": ["n", "label", "voice", "why"], "additionalProperties": False}}},
    "required": ["labels"], "additionalProperties": False,
}


def key(title):
    """A short id for a headline, the same wherever the same words appear."""
    return hashlib.sha1(" ".join(title.lower().split()).encode()).hexdigest()[:16]


def numbered(titles):
    return "Headlines:\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(titles, 1))


def short(why, words=16):
    """The model's reason, trimmed so a long answer can't fill the page. A quotation cut short is closed again."""
    parts = " ".join(str(why or "").split()).split(" ")
    text = " ".join(parts[:words]).rstrip(".,;:")
    if len(parts) <= words:
        return text
    if text.count('"') % 2:
        return text + '…"'
    if text.count("\u201c") > text.count("\u201d"):
        return text + "…\u201d"
    return text + "…"


def parse(text, titles):
    data = json.loads(text)
    return {x["n"] - 1: {**x, "why": short(x.get("why"))} for x in data["labels"]
            if 1 <= x["n"] <= len(titles) and x["label"] in LABELS and x["voice"] in VOICES}


def ask_openrouter(titles, key, post=requests.post, model=None, system=None):
    """Label one batch through OpenRouter. Same return shape as ask(); usage includes the cost in dollars.

    model and system default to the site's; validate_lean.py changes them to test another model or wording."""
    model, system = model or MODEL, system or SYSTEM
    resp = post(OPENROUTER, timeout=180, headers={"Authorization": f"Bearer {key}", "X-Title": "India News Lens",
                                                  "HTTP-Referer": "https://newslens.aldenv.online/"},
                json={"model": model, "max_tokens": 8000, "reasoning": {"effort": EFFORT},
                      "messages": [{"role": "system", "content": system}, {"role": "user", "content": numbered(titles)}],
                      "response_format": {"type": "json_schema", "json_schema": {"name": "labels", "strict": True, "schema": SCHEMA}},
                      "provider": {"require_parameters": True}, "usage": {"include": True}})
    resp.raise_for_status()
    body = resp.json()
    choice, usage = body["choices"][0], body.get("usage") or {}
    spent = (usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0), usage.get("cost", 0.0))
    if choice.get("finish_reason") != "stop":
        print(f"lean: a batch stopped with {choice.get('finish_reason')}; skipped")
        return {}, body.get("model", model), spent
    return parse(choice["message"]["content"], titles), body.get("model", model), spent


def ask(client, titles):
    """Label one batch with Anthropic's API. Returns {position: {"label", "voice"}}, the model that answered, and usage."""
    request = dict(model=MODEL, max_tokens=8000, system=SYSTEM,
                   output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
                   messages=[{"role": "user", "content": numbered(titles)}])
    if MODEL.startswith(("claude-opus", "claude-sonnet", "claude-fable")):
        # if the model declines a batch (some headlines are about violence), another model answers instead
        resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **request)
    else:
        resp = client.messages.create(**request)
    usage = (resp.usage.input_tokens, resp.usage.output_tokens, 0.0)
    if resp.stop_reason != "end_turn":           # refused or cut off: leave these unlabelled
        print(f"lean: a batch stopped with {resp.stop_reason}; skipped")
        return {}, resp.model, usage
    return parse(next(b.text for b in resp.content if b.type == "text"), titles), resp.model, usage


def default_asker():
    """The labelling function for whichever key is set, or None."""
    if os.environ.get("OPENROUTER_API_KEY"):
        key = os.environ["OPENROUTER_API_KEY"]
        return lambda titles: ask_openrouter(titles, key)
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        client = anthropic.Anthropic()
        return lambda titles: ask(client, titles)
    return None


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


def label_missing(titles, store, asker):
    """Label the titles not yet in the store, in shuffled batches. A failed batch is left for the next run."""
    todo = titles[:MAX_PER_RUN]
    random.Random(len(todo)).shuffle(todo)
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    now, spent = datetime.now(timezone.utc).isoformat(timespec="seconds"), [0, 0, 0.0]

    def run(batch):
        try:
            return batch, asker(batch)
        except Exception as err:      # network, API or a malformed answer: log it and retry these next run
            print(f"lean: a batch failed ({type(err).__name__}: {str(err)[:120]}); it will be retried next run")
            return batch, None

    with ThreadPoolExecutor(4) as pool:
        for batch, answer in pool.map(run, batches):
            if not answer:
                continue
            got, model, usage = answer
            for i in range(3):
                spent[i] += usage[i]
            for i, x in got.items():
                store[key(batch[i])] = {"key": key(batch[i]), "title": batch[i], "label": x["label"], "voice": x["voice"], "why": x["why"],
                                        "model": model, "codebook": CODEBOOK, "at": now}
    print(f"lean: labelled {sum(1 for t in todo if key(t) in store)} of {len(todo)} new headlines "
          f"with {MODEL} ({spent[0]:,} input and {spent[1]:,} output tokens" + (f", ${spent[2]:.3f})" if spent[2] else ")"))


def label_stories(stories, asker=None):
    """Attach a lean label to each outlet's main headline in India and Business stories, and count them per story.

    Returns the labels shown, for public/lean.json, which the vote endpoint checks votes against.
    """
    store = load()
    leads = [(s, c) for s in stories if s["topic"] in TOPICS for c in s["cells"] if c["heads"]]
    titles = list(dict.fromkeys(c["heads"][0]["title"] for _, c in leads))     # widest stories first
    missing = [t for t in titles if key(t) not in store]
    if missing:
        asker = asker or (default_asker() if os.environ.get("LEAN_RUN") == "1" else None)
        if asker is None:
            print(f"lean: {len(missing)} headlines have no label yet (labelling runs only with LEAN_RUN=1 and an API key)")
        else:
            label_missing(missing, store, asker)
            save(store)

    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    shown = {}
    for s, c in leads:
        head = c["heads"][0]
        k = key(head["title"])
        found = overrides.get(k) or store.get(k)
        if not found:
            continue
        why = found.get("note" if k in overrides else "why") or ""     # a person's correction shows their note
        head["lean"] = {"key": k, "label": found["label"], "voice": found["voice"], "why": why, "checked": k in overrides}
        shown[k] = {"label": found["label"], "voice": found["voice"], "why": why, "outlet": head["outlet"], "title": head["title"],
                    "model": "person" if k in overrides else found["model"], "codebook": CODEBOOK}
    for s in stories:
        counts = Counter(c["heads"][0]["lean"]["label"] for c in s["cells"] if c["heads"] and "lean" in c["heads"][0])
        s["lean"] = {label: counts[label] for label in LABELS} if counts else None
    return shown
