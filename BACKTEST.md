# Back test: rules fixed before any result was seen (17 December 2026)

**Question:** does a headline-based score measure something real about an outlet, or just noise?

**Data.** Headlines naming the BJP, its central government or its senior leaders, taken
from each outlet's public sitemap archive. Up to 60 per outlet per period, at random.
Archives hold links, not headlines, so the headline is rebuilt from the link text. Every
outlet is treated this way.

- Early period: March 2026. Republic's archive only goes back two months, so its early period is 18 October to 10 November 2026.
- Late period: 15 November to 10 December 2026.
- ThePrint was planned but refused access partway through, so it is left out.
- Deccan Herald's archive goes back about a month, so it has a late period only.

**Score.** (favourable - critical) / all headlines. +1 is all favourable, -1 is all critical.

| Test | Passes if |
|---|---|
| 1. Link text stands in for the headline | Labels from link text and from real headlines agree with kappa of at least 0.6 |
| 2. Known outlets land where research puts them | OpIndia and Republic each score above The Quint, with 95% ranges that don't overlap, in the pooled data |
| 3. Scores are stable | Across outlets, early and late scores correlate at 0.7 or more, and no outlet with both periods changes sign with both 95% ranges clear of zero |
| 4. Outlets differ by more than chance | Chi-square test across outlets, p < 0.01 |

Test 2 uses published descriptions: OpIndia as pro-BJP and The Quint as critical of the
government (Agrawal et al., ACL SRW 2022), and Republic TV's main debate show as
supportive of the ruling party ("Television Discourse Decoded", arXiv 2402.12629).
