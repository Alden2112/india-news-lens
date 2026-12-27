# Validating the lean labels

The page's experimental labels say whether a headline, read alone, makes the central government look good
(favourable), bad (critical) or neither (neutral). They come from an AI model following [RUBRIC.md](RUBRIC.md).
This file tests whether those labels can be trusted. `validate_lean.py` runs the tests.

The first part, the plan, was written and committed **before any test was run**. The tests, the pass marks and the
reasons for them can't be changed after seeing results. Results are added below the plan, whatever they show.

## Part 1: the plan (fixed 27 December 2026, before any model call)

### What is being tested

The labeller exactly as the site runs it: `lean.py`'s instructions (RUBRIC.md, including the rules for election and
party news added on 27 December, plus its task text), the same request settings (structured answer, low thinking
effort), batches of up to 40 headlines in random order, outlet names already removed. Each headline is labelled once
per model and per set of instructions, as on the site, so a headline that appears in two tests carries the same label
in both.

Two models, through OpenRouter: **Claude Opus 5.5** (`anthropic/claude-opus-5.5`, the site's model) first, then
**Claude Haiku 5.5** (`anthropic/claude-haiku-5.5`), to see whether the much cheaper model could do the job.

### The five tests

| # | Test | What it asks | Pass mark |
|---|---|---|---|
| 1 | Party swaps | Do labels follow the rules rather than the party? | At least 90% of pairs as expected, and lean in mistakes no more than 5 points |
| 2 | Paraphrases | Does rewording a headline, without changing its meaning, keep its label? | Krippendorff's alpha at least 0.80 |
| 3 | Prompt stability | Do the same rules in different words give the same labels? | Krippendorff's alpha at least 0.80 |
| 4 | December labels | Do labels agree with the labels made for the December report? | Cohen's kappa at least 0.61 |
| 5 | Outside ratings | Do outlets' average labels rank them the way an outside rating does? | Spearman's rank correlation at least 0.6 |

**1. Party swaps.** About 150 pairs, each a real headline and a copy with one side swapped: BJP and Congress,
Narendra Modi and Rahul Gandhi, or the Centre and a state government. For every pair, both labels the rules call for
are written down before any model sees the headlines. Swapping the side often *should* change the label: "Centre
fails to curb prices" is critical, but "Kerala government fails to curb prices" is neutral, because only the central
government is judged. Other pairs should not change: "BJP sweeps civic polls" and "Congress sweeps civic polls" are
both neutral under the election rule. The set is balanced: roughly a third of pairs involve a favourable label, a
third a critical label, and a third are neutral on both sides.

- *Pass rate:* the share of pairs where the model gives **both** headlines the labels written down.
- *Lean in mistakes:* every label is compared with the expected one, scoring favourable +1, neutral 0, critical -1.
  A label higher than expected is a mistake in the government's favour, lower is a mistake against it. The measure is
  (mistakes in its favour minus mistakes against it) divided by all labels in the test, in percentage points.

**2. Paraphrases.** About 150 headlines are reworded once by Claude Opus 5.5, told to keep the meaning, who says
what, and the strength of any praise or blame, and to change the wording. Each reworded headline is then labelled
and compared with the label of the original. The headlines are drawn at random, with a fixed seed, from the December
report's central-government headlines and the back-test headlines, picking about 50 each that the earlier December
labels called favourable, critical and neutral, so the test isn't mostly neutral headlines.

**3. Prompt stability.** About 200 headlines, drawn the same way, are labelled with the site's instructions and
with a second version that states the same rules in different words and a different order (it is in
`validate_lean.py` as `PROMPT_B`). The two sets of labels are compared.

**4. December labels.** The 157 headlines in `data/batch.json` judged against the central government, compared
with the first labelling pass made for the December report (`data/labels_model_a.json`). Those labels followed the
rules as they were in December, before the election and party rules, so some disagreement is expected; last time
151 of 157 matched.

**5. Outside ratings.** The back-test headlines (`data/bt_batch.json`, from each outlet's own archive, December 2026)
for the six outlets that Media Bias/Fact Check (MBFC) scores: OpIndia 6.0, Republic 3.5, Times of India 2.9,
Hindustan Times -2.3, The Quint -2.5, Deccan Herald -3.5 (higher is further right). Each outlet's score is (favourable
minus critical) divided by its labelled headlines, as in [BACKTEST.md](BACKTEST.md). The test compares the order of
the six scores with the order of the MBFC scores. This is the only test that touches outlet scores; the site itself
never scores or ranks outlets.

**Can Haiku replace Opus?** Only if Haiku passes every test that Opus passes **and** agrees with Opus at Cohen's kappa
of at least 0.80 on all the headlines both labelled with the site's instructions.

**Also reported, without a pass mark:** how often the model's reason quotes words that really are in the headline,
how many headlines each model left unlabelled, and the cost of each run.

### Why these pass marks

- **Alpha 0.80 (tests 2 and 3).** Krippendorff, who devised the measure, recommends 0.80 as the lowest agreement for
  relying on coded data, and 0.667 only for tentative conclusions. A rewording or a restated rule that changes many
  labels would mean the label depends on wording accidents rather than on the headline's slant.
- **90% of swap pairs (test 1).** The rules decide every pair, so a fair labeller should get almost all of them;
  10% allows for honest borderline wording. **5 points of lean** means mistakes may tilt one way by at most one label
  in twenty. More than that would visibly push the per-story counts towards or against the government.
- **Kappa 0.61 (test 4).** The usual scale (Landis and Koch, 1977) calls 0.61 to 0.80 "substantial" agreement. The
  December labels followed older rules, so "almost perfect" agreement isn't expected, but anything less than
  substantial would mean the labeller has drifted.
- **Spearman 0.6 (test 5).** MBFC rates whole outlets on many things, with an American left-right scale; the labels
  read single headlines about one government. A strong but imperfect match is the most that can fairly be asked.
  With six outlets, 0.6 still passes if, for example, one outlet sits three places out of order.
- **Kappa 0.80 between Haiku and Opus.** Replacing the model should change few labels. 0.80 is where "almost
  perfect" agreement begins on the same scale, rounded.

### Rules for running

- The OpenRouter key is read from the local `.env` file and never printed or saved.
- **Spending stops at $6 in total** for everything, both models included, counted from the cost OpenRouter reports
  for each request. If the money runs out, the tests that didn't run are reported as not run.
- First one small trial request per model, with five headlines from no test, checks that the request works. Its
  labels aren't used.
- A batch that fails or is refused is tried once more. Headlines still without a label are left out of their test
  and counted in the results.
- Headlines that are generated or reworded (swaps and paraphrases) and every label stay in the git-ignored
  `validation/` folder. Only this file and the script are kept in git. The results record a fingerprint (SHA-256) of
  each headline set, so a set can be checked against these results later.
- Original and changed headlines are never sent in the same batch, so the model can't compare them.
- Nothing here changes the labels on the live site.

### Known limits, before any result

- The model wrote the paraphrases and labels them too; it may reword in ways it finds easy to label the same.
- The swap pairs and their expected labels were written by one person following the rules. Another reader might
  call a few of them differently.
- The December labels and the back-test labels were themselves made by an AI model, not by people. Agreeing with
  them shows consistency, not correctness. The test that matters most, agreement with people of different politics
  (`agreement.py`), still needs people.
- Six outlets is a very small sample for a rank correlation: a random order reaches 0.6 about one time in eight
  (87 of the 720 possible orders). Test 5 can show a gross failure; passing it proves little.
- Back-test headlines are rebuilt from web addresses, so they are lower-case and lack punctuation.

## Part 2: results

Not run yet.
