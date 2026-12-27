# India News Lens

**Live page:** https://newslens.aldenv.online/

See how different news outlets headline the same Indian political story: who ran it, whether
the headline makes the government look better or worse, and who owns the outlet. Indian and
international outlets appear side by side.

It compares coverage. It doesn't tell you which outlet is right, and it doesn't claim to be unbiased.

> **Status: early experiment.** The lean labels haven't been checked against enough people yet.
> Don't use them to make claims about a named outlet until `agreement.py` gives a pass.

## What it does

1. Collects headlines from the public feeds and news sitemaps of 20 outlets: Indian newspapers, TV channels
   (their websites, not what's said on air) and news websites, plus three international outlets.
2. Groups headlines about the same story.
3. Prepares a shuffled set with outlet names removed, so labels can't be swayed by who wrote the headline.
4. Builds a news page comparing coverage and ownership, and a separate test report with headline lean.
5. Tests the labels against people with different politics.

## Set up

You need Python 3.11 or later.

    git clone <this repository>
    cd india-news-lens
    python -m venv .venv
    source .venv/bin/activate        # on Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    pytest

On Windows, also run `set PYTHONUTF8=1` (or `$env:PYTHONUTF8=1` in PowerShell) so Hindi text prints correctly.

## Make the news page

    python collect.py          # fetch headlines
    python build_site.py       # writes public/index.html

That is all it needs: stories are grouped and sorted automatically, with no labels. The page shows who covered
each story and every outlet's headline. It has no lean scores, on purpose. Ownership is hidden until a person has
checked `ownership.json` against its sources; then set `SHOW_OWNERS = True` in `build_site.py`.

The workflow in `.github/workflows/site.yml` refreshes the page and can publish it free in two places. A small Cloudflare
timer starts it every three hours, because GitHub's own schedule often skips runs; see [timer/README.md](timer/README.md).
The settings it needs are listed at the top of that file:

- **GitHub Pages:** set **Settings > Pages > Source** to **GitHub Actions**, then add the variable `PUBLISH_SITE` = `true`.
- **Cloudflare Pages, for your own domain:** add the two Cloudflare secrets, then the variables `PUBLISH_SITE` = `true` and
  `HOST` = `cloudflare`. If you run your own copy,
change `REPO_URL` and `CONTACT` at the top of `build_site.py` so mistakes are reported to you, set `OPERATOR` and
`CONTACT_EMAIL` for the About, Contact and Privacy pages (`templates/pages/`, built to `/about`, `/methodology`,
`/corrections`, `/privacy`, `/terms` and `/contact`), and change the site address in the `canonical` and `og:` tags at
the top of `templates/compare.html` and `templates/api.html` (share links use it too).

Each story has its own link, `/#<id>`, with the same id the data API uses. The link keeps working while the story's most
typical headline stays the same; once the story has left the page, the page says so. The icons and the share picture
for link previews (`static/og.png`) are copied into `public/` on every build. To redraw them after a design change, run
`python make_images.py`, which needs Chrome.

`.github/workflows/check.yml` runs `check_fresh.py` once a day. It fails, so GitHub emails you, when the live page's
headlines are more than 7 hours old or fewer than 6 updates were started by the timer in the past 24 hours, which
usually means the timer's GitHub token has expired. For your own copy, set the variable `SITE_URL` to your page's address.

### Experimental lean labels and votes

`lean.py` asks Claude whether each outlet's main headline in India and Business stories makes the central
government look good, bad or neither, using the rules in [RUBRIC.md](RUBRIC.md). Outlet names are removed
first, each headline is labelled once and cached in `data/lean.jsonl`, and changing the rules relabels
everything. It calls Claude through OpenRouter (secret `OPENROUTER_API_KEY`) or Anthropic's API (secret
`ANTHROPIC_API_KEY`). Visitors never trigger it: it runs only when you start "Update the page" by hand with
**Label new headlines** ticked, or on every update if you set the variable `LEAN_AUTO` to `true`. Labels
already made keep showing in later updates. `LEAN_MODEL` picks the model (default Claude Opus 5.5) and
`LEAN_MAX` caps how many headlines one run labels. Readers can hide every label with the page's "Show experimental
labels" switch; `LABELS_DEFAULT` in `build_site.py` sets whether labels start shown. `validate_lean.py` tests the labels
themselves, with the tests and pass marks fixed in advance in [VALIDATION.md](VALIDATION.md).

Labels cost money, and the Actions cache that holds `data/` can be lost. So after a labelling run, the workflow
saves a private copy of `data/lean.jsonl` in the site's D1 database (`labels_backup.py save`, served by
`functions/api/admin/labels.js`), and brings it back when the cache returns without it. The copy isn't kept in
git, because the repository is public. The workflow proves who it is with GitHub's OIDC token, so this needs no
extra secret, only the `DB` binding below. If you run your own copy, change `SOURCE` in that function to your
repository's name and id. `python labels_backup.py restore` also works from your computer with `ADMIN_TOKEN`.

Readers can say whether a label is right. Votes go to `functions/api/vote.js`, a Cloudflare Pages Function,
and are stored in a D1 database. To turn voting on, in the Pages project's settings add a D1 binding named
`DB` and two secrets, `VOTE_SALT` and `REVIEW_TOKEN` (any long random strings). No IP address or cookie is
stored, only a code from the connection that changes daily, to stop repeat votes.

Votes never change a label by themselves. `python review_votes.py` lists the labels readers dispute most;
a person reads each against the rules and, if it is wrong, records the fix with `--fix`, which writes
`lean_overrides.json`. The page then marks that label as checked by a person.

### Data API

`/api` describes a small, read-only API for non-commercial use: `GET /api/v1/stories`, `/api/v1/stories/{id}` and
`/api/v1/outlets`, from the current snapshot only, each outlet's main headline only, at most 50 stories a call.
Keys are approved by hand and limited per hour (`functions/api/v1/`, `lib/api.js`). Issue and withdraw them with
`python api_keys.py add|list|revoke`, which uses the `ADMIN_TOKEN` secret: add it to the Pages project, and the same
value to your `.env`, so that someone who only reviews votes with `REVIEW_TOKEN` can't issue keys. Until `ADMIN_TOKEN`
is set, both sides use `REVIEW_TOKEN` instead. To discourage bulk copying, the label
and API data sit under `/private/`, which the public gets a 404 for, and `robots.txt` asks AI-training crawlers to
stay off the site and every crawler to stay out of `/api/`.

If you run a public news page from India, check the IT Rules 2021 first. They treat a "news aggregator" as a
publisher with its own duties, unless it isn't run as a systematic business, professional or commercial activity.

## Make a labelled report

    python collect.py          # fetch headlines; sources only go back a day or two, so run it daily
    python cluster.py          # list stories, ranked by how many outlets ran them

Now edit `stories.json`. The stories in it are an example from December 2026, so replace them with
ones from your list. Each needs a title, the government being judged, and words its headlines must contain.

    python audit.py            # shows headlines your words may have missed
    python make_batch.py       # writes data/todo.json, the headlines that need a label

Label `data/todo.json` twice, independently, following [RUBRIC.md](RUBRIC.md). A person or an AI model can
do it. Save the results as `data/labels_model_a.json` and `data/labels_model_b.json`:

    {"h001": {"stance": "critical", "voice": "quoted"}, "h002": {"stance": "neutral", "voice": "none"}}

Then build the page. Headlines where the two passes disagree are marked "?" and left out of the counts.

    python report.py           # writes out/report.html

## Check the labels with people

    python make_label_page.py  # writes out/label.html, one file you can send to anyone
    python agreement.py        # compares people with each other and with the model

Ask at least four people with different politics. Put the files they send back in `labels/`. The labels pass
if the model agrees with people about as well as people agree with each other.

Those files contain initials and political leaning. Git ignores them; keep it that way.

## Other tools

- `backtest_collect.py` and `backtest.py` test whether an outlet's score holds steady over time, using rules
  fixed in advance in [BACKTEST.md](BACKTEST.md). Allow at least 100 headlines per outlet before trusting a score.
- `forum_collect.py` gathers public posts from Bluesky, Mastodon and Lemmy without keeping names. Treat the
  results as examples of what people say, not as public opinion. Your search terms largely decide the answer.

## Ground rules

Contributions are welcome if they keep to these:

- **Respect sites' wishes.** Check robots.txt, skip sites that refuse, and never open article pages. Don't add
  sources that forbid automated reading, such as Reddit or Quora.
- **Keep only the headline, a short summary and the link.** Don't commit collected data.
- **Judge every outlet and party by the same rubric.** "Critical" doesn't mean wrong or biased.
- **Keep ownership separate from lean.** It is background and must never feed into a score.
- **Show uncertainty.** Say how many headlines a number rests on, and never rank outlets on small samples.
- **Don't profile people.** No names, and no guessing an individual's politics.

Useful first contributions: checking `ownership.json`, adding Hindi and other Indian languages, adding
outlets, and a script that labels headlines with a model of your choice.

## Ownership data

`ownership.json` gives a source, year and confidence for each outlet, as found in December 2026. It was
gathered with AI help and may be wrong or out of date. Follow the sources before relying on it. To correct
something, open an issue with a link to a company filing or the outlet's own page.

## Licence

Code is under the [MIT licence](LICENSE). Headlines belong to their publishers and aren't included.
