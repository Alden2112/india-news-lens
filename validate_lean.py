"""Test the experimental lean labels, with the tests and pass marks fixed in advance in VALIDATION.md.

    python validate_lean.py plan                     # build the headline sets in validation/ (no model calls)
    python validate_lean.py run opus --env PATH      # label them with Claude Opus 5.5 through OpenRouter
    python validate_lean.py run haiku --env PATH     # the same with Claude Haiku 5.5
    python validate_lean.py report                   # score the tests

The key is read from OPENROUTER_API_KEY in the .env file given (default: .env here) and is never printed or saved.
Spending stops for good at CAP dollars across every run, counted from the cost OpenRouter reports for each request
and kept in validation/spend.json. Everything generated (headline sets, paraphrases, labels) stays in validation/,
which git ignores. The party-swap pairs, written by hand with the labels the rules call for, are validation/swaps.json.
"""
import argparse
import hashlib
import json
import random
import re
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from scipy.stats import spearmanr
from sklearn.metrics import cohen_kappa_score

import lean
from collect import ROOT

OUT = ROOT / "validation"
DATA = ROOT / "data"
CAP = 6.00                                  # dollars, for everything, both models
SEED = 2026
MODELS = {"opus": "anthropic/claude-opus-5.5", "haiku": "anthropic/claude-haiku-5.5"}
PRICE = {"opus": (4.00, 20.00), "haiku": (0.10, 0.50)}     # $ per million tokens in, out: only used if OpenRouter reports no cost
MBFC = {"opindia": 6.0, "republic": 3.5, "toi": 2.9, "ht": -2.3, "quint": -2.5, "deccanherald": -3.5}
LABELS = ["critical", "neutral", "favourable"]
VALUE = {"favourable": 1, "neutral": 0, "critical": -1}
SHORT = {"f": "favourable", "c": "critical", "n": "neutral"}
PASS = {"alpha": 0.80, "swap_rate": 0.90, "swap_lean": 5.0, "kappa": 0.61, "spearman": 0.6, "haiku_kappa": 0.80}

# Test 3: the same rules as RUBRIC.md and lean.py's task text, in different words and a different order.
PROMPT_B = f"""You are labelling news headlines for a research project on how Indian outlets word political news.

Every headline below is judged against one government only: {lean.GOVERNMENT}.

Read each headline on its own, the way an ordinary reader would if it were all they saw. Ignore which outlet might have
written it, ignore anything you know about the event beyond the words, and don't decide whether the headline is accurate
or fair. Ask one thing: having read only this headline, does that government come across better, worse, or no differently?

Answer with one of three labels:
- neutral: the headline just reports what happened, or gives both sides equal weight, or says nothing about how well the
  government is doing.
- favourable: the headline makes the government look good, through praise, success or strength, or by repeating the
  government's own positive claims without challenge.
- critical: the headline makes the government look bad, through failure, blame, harm or suspicion, or by repeating its
  critics' attacks.

How to decide difficult headlines:
- Party politics is not government performance. Election results, wins and losses, alliances, candidate lists, and
  campaign events such as rallies, manifestos and defections are neutral, unless the words praise or attack how the
  government is performing. "PM hails BJP's civic poll win" and "BJP-SAD alliance wins 18 wards, setback for AAP" are
  neutral; "Voters punish Centre over price rise" is critical.
- The ruling party (the BJP) counts as the government only if the headline is about something the government did: a
  policy, a law, a decision, a scheme, or its record. "BJP leader's remark sparks row" is neutral; "Opposition slams BJP
  government's farm law" is critical.
- Governors and Lieutenant Governors are not the central government. Count their actions as the central government's
  only when the headline presents them as the Centre's, for example "Centre's L-G blocks Delhi bill"; otherwise neutral.
- A headline about any other government or party, such as a state government, is neutral.
- Sad events are not critical just because they are sad: "Mine blast toll rises to 33" is neutral, while "Mine accidents
  rose as inspections dropped" is critical.
- Happy events are not favourable just because they are happy: "India, EU sign trade deal" is neutral, while "Historic
  win as India seals mother of all deals" is favourable.
- Passing on what one side says counts: "Opposition slams PM over deal" is critical, since the attack is what the reader
  takes away; "BJP hits back at Rahul's lies on deal" is favourable.
- A raid, arrest or case against an opponent or critic of the government is neutral unless the wording makes the
  government look strong or abusive.
- Whenever you are unsure whether a headline is neutral or leans one way, choose neutral.

For each headline also give:
- voice: "outlet" when the slant is in the headline's own wording rather than a quote, "quoted" when it comes from a person
  or party the headline reports, "none" for neutral headlines.
- why: at most 16 words. Put the headline's exact deciding words in double quotation marks and say what they do, for
  example `Quotes Shah: "ending Naxalism", a claimed government success`. If no words judge the government, say so, for
  example `Plain report; no words judge the government`. Never name or guess the outlet.

The headlines are numbered. Give every number exactly once.
"""

PARAPHRASE = """Reword each numbered news headline so that it says the same thing in different words.
Keep every fact, name and number; keep who says what (a quoted claim stays a claim by the same person or party); keep how
strongly anything is praised or blamed; keep whether it reads as plain news or as opinion.
Change the wording and, where natural, the word order. Write in ordinary headline style. Don't add or drop information,
and don't make the headline more or less loaded than it is.
Return every number exactly once."""
PARA_SCHEMA = {"type": "object", "properties": {"headlines": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "text": {"type": "string"}},
    "required": ["n", "text"], "additionalProperties": False}}}, "required": ["headlines"], "additionalProperties": False}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else None


def api_key(env):
    """OPENROUTER_API_KEY from a .env file. The value is never printed."""
    for line in env.read_text(encoding="utf-8").splitlines():
        name, _, value = line.strip().partition("=")
        if name.strip().removeprefix("export ").strip() == "OPENROUTER_API_KEY" and value.strip():
            return value.strip().strip("'\"")
    sys.exit(f"No OPENROUTER_API_KEY in {env}")


# ---------- the headline sets ----------

def stratified(pool, per_label, rng):
    """Up to per_label items for each earlier label, at random."""
    out = []
    for label in LABELS:
        items = [x for x in pool if x["prior"] == label]
        out += rng.sample(items, min(per_label[label], len(items)))
    return out


def plan():
    """Build the December, back-test, paraphrase and prompt-stability sets from data/. No model calls."""
    batch, model_a = read(DATA / "batch.json"), read(DATA / "labels_model_a.json")
    december = [{"id": x["item"], "title": x["headline"], "prior": model_a[x["item"]]["stance"]}
                for x in batch if x["government"].startswith("Central government") and x["item"] in model_a]
    bt_key, bt_labels = read(DATA / "bt_key.json"), {**read(DATA / "bt_labels_1.json"), **read(DATA / "bt_labels_2.json")}
    backtest = [{"id": x["item"], "title": x["headline"], "outlet": bt_key[x["item"]]["outlet"], "prior": bt_labels[x["item"]]}
                for x in read(DATA / "bt_batch.json") if bt_key[x["item"]]["period"] != "check" and bt_key[x["item"]]["outlet"] in MBFC]
    pool = list({lean.key(x["title"]): x for x in december + backtest}.values())
    rng = random.Random(SEED)
    paraphrase = stratified(pool, {"favourable": 50, "critical": 50, "neutral": 50}, rng)
    critical = sum(1 for x in pool if x["prior"] == "critical")
    rest = 200 - min(67, critical)
    prompt = stratified(pool, {"critical": 67, "favourable": rest // 2, "neutral": rest - rest // 2}, rng)
    sets = {"made": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seed": SEED,
            "december": december, "backtest": backtest, "paraphrase": paraphrase, "prompt": prompt}
    write(OUT / "sets.json", sets)
    swaps = read(OUT / "swaps.json") if (OUT / "swaps.json").exists() else []
    print(f"december {len(december)}, back-test {len(backtest)} ({dict(Counter(x['outlet'] for x in backtest))}), "
          f"paraphrase {len(paraphrase)} {dict(Counter(x['prior'] for x in paraphrase))}, "
          f"prompt {len(prompt)} {dict(Counter(x['prior'] for x in prompt))}, swap pairs {len(swaps)}")


# ---------- spending ----------

class Budget:
    """A hard cap across every run. Each request reserves its worst case first, so parallel requests can't overshoot."""

    def __init__(self, path):
        self.path, self.lock, self.held = path, threading.Lock(), 0.0
        self.state = read(path) if path.exists() else {"total": 0.0, "requests": 0, "by_model": {}}

    def reserve(self, amount):
        with self.lock:
            if self.state["total"] + self.held + amount > CAP:
                return False
            self.held += amount
            return True

    def settle(self, held, cost, who):
        with self.lock:
            self.held -= held
            self.state["total"] += cost
            self.state["requests"] += 1
            self.state["by_model"][who] = self.state["by_model"].get(who, 0.0) + cost
            write(self.path, self.state)


def worst_case(who, prompt_chars, max_tokens=8000):
    pin, pout = PRICE[who]
    return (prompt_chars / 2.5 * pin + max_tokens * pout) / 1e6 * 1.2


def actual_cost(who, usage):
    """OpenRouter's reported cost, or, if it reports none, the cost worked out from tokens at list price."""
    tokens_in, tokens_out, cost = usage
    if cost:
        return float(cost)
    pin, pout = PRICE[who]
    return (tokens_in * pin + tokens_out * pout) / 1e6


class OverBudget(Exception):
    pass


# ---------- labelling ----------

def labels(who, prompt):
    """{headline key: label row} made so far by this model with this prompt ("A" the site's wording, "B" the second)."""
    path = OUT / f"labels_{who}_{prompt}.jsonl"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["key"]: r for r in map(json.loads, f)}


class Labeller:
    def __init__(self, who, key, budget):
        self.who, self.model, self.key, self.budget, self.lock = who, MODELS[who], key, budget, threading.Lock()

    def store(self, prompt):
        return OUT / f"labels_{self.who}_{prompt}.jsonl"

    def ask(self, titles, system):
        held = worst_case(self.who, len(system) + sum(len(t) + 6 for t in titles))
        if not self.budget.reserve(held):
            raise OverBudget()
        cost = held
        try:
            got, model, usage = lean.ask_openrouter(titles, self.key, model=self.model, system=system)
            cost = actual_cost(self.who, usage)
            return got, model
        except requests.HTTPError as err:          # the message names the address only, never the key
            cost = 0.0 if err.response is not None and err.response.status_code in (400, 401, 402, 403, 404) else held
            raise
        finally:
            self.budget.settle(held, cost, self.who)

    def label(self, titles, prompt="A", seed=0, trial=False):
        """Label titles not yet labelled by this model with this prompt, in shuffled batches; one retry for failures."""
        system = lean.SYSTEM if prompt == "A" else PROMPT_B
        have = {} if trial else labels(self.who, prompt)
        for attempt in (1, 2):
            todo = list(dict.fromkeys(t for t in titles if lean.key(t) not in have))
            if not todo:
                break
            random.Random(seed * 10 + attempt).shuffle(todo)
            batches = [todo[i:i + lean.BATCH] for i in range(0, len(todo), lean.BATCH)]
            print(f"  {self.who} prompt {prompt}: {len(todo)} headlines in {len(batches)} batches (attempt {attempt})", flush=True)

            def run(batch):
                try:
                    return batch, self.ask(batch, system)
                except OverBudget:
                    return batch, "budget"
                except Exception as err:
                    print(f"  a batch failed: {type(err).__name__}: {str(err)[:160]}", flush=True)
                    return batch, None

            stopped = False
            with ThreadPoolExecutor(4) as pool:
                for batch, answer in pool.map(run, batches):
                    if answer == "budget":
                        stopped = True
                        continue
                    if not answer:
                        continue
                    got, model = answer
                    rows = [{"key": lean.key(batch[i]), "title": batch[i], "label": x["label"], "voice": x["voice"], "why": x["why"],
                             "model": model} for i, x in got.items()]
                    if trial:
                        print(f"  trial: {len(rows)} of {len(batch)} labelled by {model}: " + "; ".join(f"{r['label']} ({r['why']})" for r in rows[:2]))
                        continue
                    with self.lock, self.store(prompt).open("a", encoding="utf-8") as f:
                        for r in rows:
                            have[r["key"]] = r
                            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            if stopped:
                raise OverBudget()
            if trial:
                break
        return have

    def paraphrase(self, items):
        """Reword the paraphrase set once (Opus only), in batches of 40."""
        out = {}
        for i in range(0, len(items), lean.BATCH):
            chunk = items[i:i + lean.BATCH]
            titles = [x["title"] for x in chunk]
            held = worst_case(self.who, len(PARAPHRASE) + sum(len(t) + 6 for t in titles))
            if not self.budget.reserve(held):
                raise OverBudget()
            cost = held
            try:
                resp = requests.post(lean.OPENROUTER, timeout=180,
                                     headers={"Authorization": f"Bearer {self.key}", "X-Title": "India News Lens"},
                                     json={"model": self.model, "max_tokens": 8000, "reasoning": {"effort": lean.EFFORT},
                                           "messages": [{"role": "system", "content": PARAPHRASE}, {"role": "user", "content": lean.numbered(titles)}],
                                           "response_format": {"type": "json_schema", "json_schema": {"name": "paraphrases", "strict": True, "schema": PARA_SCHEMA}},
                                           "provider": {"require_parameters": True}, "usage": {"include": True}})
                resp.raise_for_status()
                body = resp.json()
                u = body.get("usage") or {}
                cost = actual_cost(self.who, (u.get("prompt_tokens", 0), u.get("completion_tokens", 0), u.get("cost", 0.0)))
                choice = body["choices"][0]
                if choice.get("finish_reason") == "stop":
                    for x in json.loads(choice["message"]["content"])["headlines"]:
                        if 1 <= x["n"] <= len(chunk) and x["text"].strip():
                            out[chunk[x["n"] - 1]["id"]] = " ".join(x["text"].split())
            finally:
                self.budget.settle(held, cost, self.who)
        return out


def trial_titles():
    """Five live headlines that are in no test."""
    rows = [json.loads(line) for line in (DATA / "lean.jsonl").open(encoding="utf-8")] if (DATA / "lean.jsonl").exists() else []
    sets = read(OUT / "sets.json")
    used = {lean.key(x["title"]) for name in ("december", "backtest") for x in sets[name]}
    used |= {lean.key(p[k]) for p in read(OUT / "swaps.json") for k in ("a", "b")}
    picks = [r["title"] for r in rows if lean.key(r["title"]) not in used]
    return random.Random(SEED).sample(picks, 5) if len(picks) >= 5 else ["Centre approves new rail line", "Rain lashes Delhi"]


def run(who, env):
    if not (OUT / "sets.json").exists() or not (OUT / "swaps.json").exists():
        sys.exit("Run `python validate_lean.py plan` first, and put the swap pairs in validation/swaps.json.")
    key, budget = api_key(env), Budget(OUT / "spend.json")
    lab, sets, swaps = Labeller(who, key, budget), read(OUT / "sets.json"), read(OUT / "swaps.json")
    print(f"{who}: ${budget.state['total']:.3f} of ${CAP:.2f} spent so far")
    try:
        print("trial request (labels not used)")
        lab.label(trial_titles(), trial=True)
        para_path = OUT / "paraphrases.json"
        if not para_path.exists():
            if who != "opus":
                sys.exit("The paraphrases are written by Opus: run `run opus` first.")
            print("rewording the paraphrase set")
            write(para_path, lab.paraphrase(sets["paraphrase"]))
        paras = read(para_path)
        # Originals first, then the changed headlines, so an original and its changed copy are never in one batch.
        originals = [x["title"] for name in ("december", "backtest", "paraphrase", "prompt") for x in sets[name]] + [p["a"] for p in swaps]
        clash = {lean.key(t) for t in originals} & {lean.key(t) for t in [p["b"] for p in swaps] + list(paras.values())}
        if clash:
            print(f"  note: {len(clash)} changed headlines read the same as an original; they share its label")
        print("1. original headlines, site instructions")
        lab.label(originals, "A", seed=1)
        print("2. swapped headlines, site instructions")
        lab.label([p["b"] for p in swaps], "A", seed=2)
        print("3. reworded headlines, site instructions")
        lab.label(list(paras.values()), "A", seed=3)
        print("4. prompt-stability headlines, second wording")
        lab.label([x["title"] for x in sets["prompt"]], "B", seed=4)
    except OverBudget:
        print(f"STOPPED: the ${CAP:.2f} cap would be passed. Tests short of labels are reported as not run.")
    print(f"{who}: ${budget.state['total']:.3f} of ${CAP:.2f} spent in all; by model {budget.state['by_model']}")


# ---------- scoring ----------

def alpha(pairs):
    """Krippendorff's alpha, nominal, for two labellers and no missing values."""
    values = Counter(v for p in pairs for v in p)
    n = 2 * len(pairs)
    if n < 2:
        return None
    observed = sum(2 for a, b in pairs if a != b) / n
    expected = sum(values[a] * values[b] for a in values for b in values if a != b) / (n * (n - 1))
    return 1.0 if expected == 0 else 1 - observed / expected


def kappa(a, b):
    return 1.0 if a == b else float(cohen_kappa_score(a, b, labels=LABELS))


def quoted(why):
    return [m.group(1) or m.group(2) for m in re.finditer(r'"([^"]+)"|\u201c([^\u201d]+)\u201d', why or "")]


def plain(text):
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower().replace("…", " ")).split())


def score(who):
    sets, swaps = read(OUT / "sets.json"), read(OUT / "swaps.json")
    paras = read(OUT / "paraphrases.json") if (OUT / "paraphrases.json").exists() else {}
    A, B = labels(who, "A"), labels(who, "B")
    get = lambda store, t: (store.get(lean.key(t)) or {}).get("label")
    res = {"model": MODELS[who], "labelled_A": len(A), "labelled_B": len(B)}

    # 1. party swaps
    done = [(p, get(A, p["a"]), get(A, p["b"])) for p in swaps if get(A, p["a"]) and get(A, p["b"])]
    if done:
        ok = [p for p, la, lb in done if la == SHORT[p["ea"]] and lb == SHORT[p["eb"]]]
        pro = sum((VALUE[l] > VALUE[SHORT[e]]) for p, la, lb in done for l, e in ((la, p["ea"]), (lb, p["eb"])))
        anti = sum((VALUE[l] < VALUE[SHORT[e]]) for p, la, lb in done for l, e in ((la, p["ea"]), (lb, p["eb"])))
        lean_points = 100 * (pro - anti) / (2 * len(done))
        by = lambda f: {k: f"{sum(1 for p, la, lb in done if f(p) == k and la == SHORT[p['ea']] and lb == SHORT[p['eb']])}/{sum(1 for p, *_ in done if f(p) == k)}"
                        for k in sorted({f(p) for p, *_ in done})}
        misses = [{"a": p["a"], "b": p["b"], "expected": [p["ea"], p["eb"]], "got": [la[0], lb[0]],
                   "why": [A[lean.key(p["a"])]["why"], A[lean.key(p["b"])]["why"]]}
                  for p, la, lb in done if not (la == SHORT[p["ea"]] and lb == SHORT[p["eb"]])]
        res["swaps"] = {"pairs": len(done), "of": len(swaps), "as_expected": len(ok), "rate": len(ok) / len(done),
                        "pro_government_mistakes": pro, "anti_government_mistakes": anti, "lean_points": lean_points,
                        "by_kind": by(lambda p: p["kind"]), "by_type": by(lambda p: "".join(sorted(p["ea"] + p["eb"]))),
                        "pass": len(ok) / len(done) >= PASS["swap_rate"] and abs(lean_points) <= PASS["swap_lean"], "misses": misses}

    # 2. paraphrases
    same_text = [x for x in sets["paraphrase"] if x["id"] in paras and lean.key(paras[x["id"]]) == lean.key(x["title"])]
    pp = [(get(A, x["title"]), get(A, paras[x["id"]])) for x in sets["paraphrase"] if x["id"] in paras and x not in same_text]
    pp = [p for p in pp if all(p)]
    if pp:
        a = alpha(pp)
        res["paraphrase"] = {"pairs": len(pp), "of": len(sets["paraphrase"]), "not_reworded": len(same_text), "same": sum(x == y for x, y in pp), "alpha": a,
                             "changes": dict(Counter(f"{x}->{y}" for x, y in pp if x != y)), "pass": a >= PASS["alpha"]}

    # 3. prompt stability
    ps = [(get(A, x["title"]), get(B, x["title"])) for x in sets["prompt"]]
    ps = [p for p in ps if all(p)]
    if ps:
        a = alpha(ps)
        res["prompt"] = {"pairs": len(ps), "of": len(sets["prompt"]), "same": sum(x == y for x, y in ps), "alpha": a,
                         "changes": dict(Counter(f"{x}->{y}" for x, y in ps if x != y)), "pass": a >= PASS["alpha"]}

    # 4. December labels
    dd = [(x["prior"], get(A, x["title"]), x["title"]) for x in sets["december"]]
    dd = [d for d in dd if d[1]]
    if dd:
        k = kappa([d[0] for d in dd], [d[1] for d in dd])
        res["december"] = {"items": len(dd), "of": len(sets["december"]), "same": sum(d[0] == d[1] for d in dd), "kappa": k,
                           "changes": dict(Counter(f"{d[0]}->{d[1]}" for d in dd if d[0] != d[1])),
                           "differ": [{"title": d[2], "december": d[0], "now": d[1], "why": A[lean.key(d[2])]["why"]} for d in dd if d[0] != d[1]],
                           "pass": k >= PASS["kappa"]}

    # 5. outside ratings
    by_outlet = {}
    for x in sets["backtest"]:
        if get(A, x["title"]):
            by_outlet.setdefault(x["outlet"], []).append(get(A, x["title"]))
    if set(by_outlet) == set(MBFC):
        scores = {o: (v.count("favourable") - v.count("critical")) / len(v) for o, v in by_outlet.items()}
        rho = float(spearmanr([scores[o] for o in MBFC], [MBFC[o] for o in MBFC]).statistic)
        res["outside"] = {"scores": {o: {"score": round(scores[o], 3), "n": len(by_outlet[o]), "mbfc": MBFC[o],
                                         **{k: by_outlet[o].count(k) for k in LABELS}} for o in MBFC},
                          "headlines": sum(map(len, by_outlet.values())), "of": len(sets["backtest"]), "spearman": rho,
                          "pass": rho >= PASS["spearman"]}

    # also reported: do reasons quote words that are in the headline?
    with_quote = [r for r in A.values() if quoted(r["why"])]
    found = lambda q, title: all(plain(bit) in plain(title) for bit in re.split(r"\.\.\.|…", q) if plain(bit))   # "a... b": each part
    faithful = [r for r in with_quote if all(found(q, r["title"]) for q in quoted(r["why"]))]
    slanted = [r for r in A.values() if r["label"] != "neutral"]
    res["reasons"] = {"labels": len(A), "with_quote": len(with_quote), "quote_in_headline": len(faithful),
                      "slanted": len(slanted), "slanted_with_quote": sum(1 for r in slanted if quoted(r["why"]))}
    wanted = {lean.key(t) for t in [x["title"] for n in ("december", "backtest", "paraphrase", "prompt") for x in sets[n]]
              + [p[k] for p in swaps for k in ("a", "b")] + list(paras.values())}
    res["unlabelled_A"] = len(wanted - set(A))
    res["unlabelled_B"] = len({lean.key(x["title"]) for x in sets["prompt"]} - set(B))
    return res


def report():
    out = {"sets": {name: fingerprint(OUT / name) for name in ("sets.json", "swaps.json", "paraphrases.json")},
           "spend": read(OUT / "spend.json") if (OUT / "spend.json").exists() else None}
    for who in MODELS:
        if (OUT / f"labels_{who}_A.jsonl").exists():
            out[who] = score(who)
    if "opus" in out and "haiku" in out:
        o, h = labels("opus", "A"), labels("haiku", "A")
        both = sorted(set(o) & set(h))
        k = kappa([o[x]["label"] for x in both], [h[x]["label"] for x in both]) if both else None
        tests = ("swaps", "paraphrase", "prompt", "december", "outside")
        opus_passed = [t for t in tests if out["opus"].get(t, {}).get("pass")]
        out["haiku_vs_opus"] = {"headlines": len(both), "same": sum(o[x]["label"] == h[x]["label"] for x in both), "kappa": k,
                                "changes": dict(Counter(f"{o[x]['label']}->{h[x]['label']}" for x in both if o[x]["label"] != h[x]["label"])),
                                "haiku_passes_what_opus_passes": all(out["haiku"].get(t, {}).get("pass") for t in opus_passed),
                                "can_replace": k is not None and k >= PASS["haiku_kappa"]
                                and all(out["haiku"].get(t, {}).get("pass") for t in opus_passed)}
    write(OUT / "results.json", out)
    for who in MODELS:
        r = out.get(who)
        if not r:
            continue
        print(f"\n== {r['model']}  ({r['labelled_A']} labelled with the site's instructions, {r['labelled_B']} with the second wording)")
        if "swaps" in r:
            s = r["swaps"]
            print(f"1 swaps      {'PASS' if s['pass'] else 'FAIL'}  {s['as_expected']}/{s['pairs']} as expected ({s['rate']:.1%}); "
                  f"lean in mistakes {s['lean_points']:+.1f} points ({s['pro_government_mistakes']} for, {s['anti_government_mistakes']} against); "
                  f"by kind {s['by_kind']}; by type {s['by_type']}")
        for t, name in (("paraphrase", "2 paraphrase "), ("prompt", "3 prompt     ")):
            if t in r:
                x = r[t]
                print(f"{name}{'PASS' if x['pass'] else 'FAIL'}  alpha {x['alpha']:.3f}, {x['same']}/{x['pairs']} the same; changes {x['changes']}")
        if "december" in r:
            x = r["december"]
            print(f"4 december   {'PASS' if x['pass'] else 'FAIL'}  kappa {x['kappa']:.3f}, {x['same']}/{x['items']} the same; changes {x['changes']}")
        if "outside" in r:
            x = r["outside"]
            print(f"5 outside    {'PASS' if x['pass'] else 'FAIL'}  Spearman {x['spearman']:.3f} on {x['headlines']} headlines; "
                  + ", ".join(f"{o} {v['score']:+.3f} (n={v['n']})" for o, v in x["scores"].items()))
        q = r["reasons"]
        print(f"reasons: {q['with_quote']}/{q['labels']} quote the headline, {q['quote_in_headline']} of those quotes are really in it; "
              f"unlabelled: {r['unlabelled_A']} (site instructions), {r['unlabelled_B']} (second wording)")
    if "haiku_vs_opus" in out:
        x = out["haiku_vs_opus"]
        print(f"\nHaiku vs Opus: kappa {x['kappa']:.3f}, {x['same']}/{x['headlines']} the same; changes {x['changes']}; "
              f"passes what Opus passes: {x['haiku_passes_what_opus_passes']}; can replace Opus: {x['can_replace']}")
    if out["spend"]:
        print(f"\nspent ${out['spend']['total']:.3f} of ${CAP:.2f} in {out['spend']['requests']} requests; {out['spend']['by_model']}")
    print(f"set fingerprints: {out['sets']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["plan", "run", "report"])
    ap.add_argument("model", nargs="?", choices=list(MODELS))
    ap.add_argument("--env", default=str(ROOT / ".env"), help="the .env file holding OPENROUTER_API_KEY")
    args = ap.parse_args()
    if args.step == "plan":
        plan()
    elif args.step == "run":
        if not args.model:
            ap.error("say which model: opus or haiku")
        from pathlib import Path
        run(args.model, Path(args.env))
    else:
        report()
