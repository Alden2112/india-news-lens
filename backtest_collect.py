"""Collect past headlines about the BJP government and write a blind labelling set."""
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.parse import unquote, urlsplit

import requests

from collect import ROOT, Blocked, get

EARLY = (date(2026, 3, 1), date(2026, 3, 31))
LATE = (date(2026, 11, 15), date(2026, 12, 10))
REPUBLIC_EARLY = (date(2026, 10, 18), date(2026, 11, 10))
PER_CELL = 60
SLUG_CHECK = 120
TOPIC = re.compile(r"\b(modi|bjps?|nda|amit shah|union minister|nirmala sitharaman|sitharaman|jaishankar|rajnath|yogi adityanath|cm yogi)\b|^centre\b|\bmodi govt\b")
OFF_TOPIC = re.compile(r"\b(lalit modi|nirav modi|sushil modi|horoscope|ipl|stadium|quiz|news ?wrap|live updates|highlights)\b")
NOT_NEWS = re.compile(r"/(photos?|videos?|web-?stories|shorts|gallery|entertainment|sports?|cricket|education|lifestyle|hindi|telugu|bangla|tamil|marathi)/")


def days(span):
    return [span[0] + timedelta(n) for n in range((span[1] - span[0]).days + 1)]


def maps(outlet, span):
    """Sitemap URLs covering a period."""
    months = sorted({(d.year, d.month) for d in days(span)})
    name = lambda m: date(2000, m, 1).strftime("%B")
    if outlet == "ht":
        return [f"https://www.hindustantimes.com/sitemap/{name(m).lower()}-{y}.xml" for y, m in months]
    if outlet == "toi":
        return [f"https://timesofindia.indiatimes.com/staticsitemap/toi/category/india/{y}-{name(m)}-1.xml" for y, m in months]
    if outlet == "thehindu":
        return [f"https://www.thehindu.com/sitemap/archive/all/{d:%Y%m%d}_1.xml" for d in days(span)]
    if outlet == "quint":
        return [f"https://www.thequint.com/sitemap/sitemap-daily-{d:%Y-%m-%d}.xml" for d in days(span)]
    if outlet == "deccanherald":
        return [f"https://www.deccanherald.com/sitemap/sitemap-daily-{d:%Y-%m-%d}.xml" for d in days(span)]
    if outlet == "republic":
        return [f"https://www.republicworld.com/sitemaps/sitemaps.xml?yyyy={d:%Y}&mm={d:%m}&dd={d:%d}" for d in days(span)]
    raise ValueError(outlet)


def entries(url, robots):
    text = get(url, robots).decode("utf-8", "replace")
    for block in re.findall(r"<url>.*?</url>", text, re.S):
        loc = re.search(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>", block, re.S)
        mod = re.search(r"<(?:lastmod|news:publication_date)>\s*(?:<!\[CDATA\[)?(\d{4}-\d\d-\d\d)", block)
        if loc:
            yield loc.group(1), date.fromisoformat(mod.group(1)) if mod else None


def opindia(robots, span):
    """OpIndia numbers its sitemaps; pick the ones whose dates overlap the period, then use the month in the link, or lastmod if there is none."""
    text, rows = get("https://www.opindia.com/sitemap_index.xml", robots).decode("utf-8", "replace"), []
    for kind in ("post", "news-updates"):
        pages = re.findall(rf"<loc>(\S*?/{kind}-sitemap(\d+)\.xml)</loc>\s*<lastmod>(\d{{4}}-\d\d-\d\d)", text)
        pages = sorted((int(n), u, date.fromisoformat(d)) for u, n, d in pages)
        for before, (_, url, last) in zip([None] + pages[:-1], pages):
            if last >= span[0] and (before is None or before[2] <= span[1]):
                rows += entries(url, robots)
                time.sleep(0.5)
    months = {f"/{d:%Y/%m}/" for d in days(span)}
    dated = lambda u: re.search(r"/20\d\d/\d\d/", u)
    return [(u, d) for u, d in rows if (any(m in u for m in months) if dated(u) else d and span[0] <= d <= span[1])]


def headline(url):
    """Rebuild a headline from a link: the longest hyphenated part, without ids."""
    parts = [p for p in unquote(urlsplit(url).path).split("/") if "-" in p]
    if not parts:
        return ""
    slug = re.sub(r"\.(html?|ece|cms|xml)$", "", max(parts, key=lambda p: p.count("-")))
    slug = re.sub(r"-(?:\d{6,}|ws-[a-z-]+\d*|article\d+)$", "", slug)
    text = slug.replace("-", " ").strip().lower()
    text = re.sub(r"( \d{7,})?( 20\d\d \d\d \d\d)$", "", text)           # India Today and Republic end with an id or date
    return re.sub(r" (news18|n18|ws l|\d{7,})$", "", text)


def wanted(url):
    text = headline(url)
    return len(text.split()) >= 5 and TOPIC.search(text) and not OFF_TOPIC.search(text) and not NOT_NEWS.search(url)


def collect_outlet(outlet):
    robots, log, cells = {}, [], {}
    spans = {"early": REPUBLIC_EARLY if outlet == "republic" else EARLY, "late": LATE}
    if outlet == "deccanherald":
        spans.pop("early")
    try:
        for period, span in spans.items():
            if outlet == "opindia":
                rows = opindia(robots, span)
            else:
                rows = []
                for u in maps(outlet, span):
                    try:
                        rows += entries(u, robots)
                    except requests.RequestException as err:
                        log.append(f"{u}: {err}")
                    time.sleep(0.3)
            # daily maps date themselves; monthly ones are cut to the period by lastmod, OpIndia inside opindia()
            daily = outlet in ("thehindu", "quint", "deccanherald", "republic")
            whole_month = outlet == "opindia" and span == EARLY      # an old post edited later keeps its link month
            keep = {headline(u): u for u, d in rows if wanted(u) and (daily or whole_month or (d and span[0] <= d <= span[1]))}
            cells[period] = {"listed": len(rows), "on_topic": keep}
    except (requests.RequestException, Blocked) as err:
        log.append(f"{outlet}: {err}")
    return outlet, cells, log


def main():
    batch, key = [], {}
    with ThreadPoolExecutor(8) as pool:
        for outlet, cells, log in pool.map(collect_outlet, ["thehindu", "toi", "ht", "republic", "opindia", "quint", "deccanherald"]):
            for period, cell in cells.items():
                texts = sorted(cell["on_topic"])
                chosen = random.Random(f"7/{outlet}/{period}").sample(texts, min(PER_CELL, len(texts)))
                print(f"{outlet:13} {period:5} {cell['listed']:6} listed {len(texts):5} on topic {len(chosen):3} sampled")
                batch += [{"headline": t, "_": {"outlet": outlet, "period": period, "url": cell["on_topic"][t]}} for t in chosen]
            for line in log[:4]:
                print("   problem:", line[:200])
    # Test 1: the same current headlines, shown as link text instead of the real headline
    now = {x["item"]: x for x in json.loads((ROOT / "data" / "batch.json").read_text(encoding="utf-8"))}
    where, store = json.loads((ROOT / "data" / "key.json").read_text(encoding="utf-8")), {}
    for line in (ROOT / "data" / "articles.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        store[r["id"]] = r["url"]
    pool = [i for i in sorted(now) if len(headline(store[where[i]["article"]]).split()) >= 5]
    for i in random.Random(3).sample(pool, SLUG_CHECK):
        batch.append({"headline": headline(store[where[i]["article"]]), "government": now[i]["government"],
                      "_": {"outlet": where[i]["outlet"], "period": "check", "item": i}})
    random.Random(5).shuffle(batch)
    for n, row in enumerate(batch, 1):
        key[f"b{n:04}"] = row.pop("_")
        row["item"] = f"b{n:04}"
        row.setdefault("government", "BJP governments (Centre or BJP-run states)")
    for name, obj in (("bt_batch", [{k: r[k] for k in ("item", "government", "headline")} for r in batch]), ("bt_key", key)):
        (ROOT / "data" / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(batch), "to label")


if __name__ == "__main__":
    main()
