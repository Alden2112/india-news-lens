# Outlets' feed terms

> **This is not legal advice.** It is a first pass by the project, made with AI tools, for a lawyer to review. Some terms
> could not be read at all, and some were seen only as search-engine snippets. Check every page by hand before relying
> on it.

Checked on 27 December 2026. Each outlet's result is also stored in `outlets.json` as a `terms` field, which the build
reads. The question was narrow: may India News Lens pass an outlet's headline and link on to other services through
its key-based, non-commercial data API (`/api`)?

## What the statuses mean

- **ok**: the terms clearly allow headline-plus-link reuse, or plainly don't restrict it. *No outlet got this.*
- **personal-use-only**: the terms limit use to the reader's own, or forbid copying or distributing content without
  written permission. **The API leaves out these outlets' headlines.** They stay on the page, and in the API's outlet
  list with `"in_api": false` and a short `why_not_in_api`. Stories list them under `not_in_api` when they covered the
  story.
- **unclear**: the terms couldn't be read, or they were seen only in search snippets that grant feed use on conditions
  the API may not meet. These outlets stay in the API for now.
- **no-terms-found**: looked, found nothing. *No outlet got this.*

Where a page refused our fetch but search snippets showed it, I used this rule. Snippets showing only a personal-use
limit gave **personal-use-only**. Snippets showing a feed licence with conditions gave **unclear**. Every note says
which pages were read directly and which were seen only in snippets.

## Outlets

The robots.txt column covers the two user agents `collect.py` checks, `india-news-lens` and `Claude-User`, for every
feed and sitemap URL below. Both were allowed on every URL except DD News, whose robots.txt could not be reached from
here on 27 December. A note says when a site blocks AI-training crawlers such as ClaudeBot or GPTBot. That is
separate from these two agents.

| Outlet | Feeds and sitemaps read | Terms status | Terms page | What the terms say | robots.txt |
|---|---|---|---|---|---|
| The Hindu | `thehindu.com/news/national/feeder/default.rss`, `thehindu.com/sitemap/googlenews/all/all.xml` | unclear | [RSS page](https://www.thehindu.com/rssfeeds/), [terms of use](https://www.thehindu.com/termsofuse/) | Not read. Claude's web tools refuse thehindu.com, for page fetches and for searches. | Both allowed. Blocks GPTBot, ChatGPT-User, ClaudeBot, Claude-Web, anthropic-ai, CCBot, PerplexityBot and others site-wide. |
| Times of India | `timesofindia.indiatimes.com/rssfeeds/-2128936835.cms`, `/rssfeedstopstories.cms`, `/sitemap/today`, `/sitemap/yesterday` | **personal-use-only** | [RSS page](https://timesofindia.indiatimes.com/rss.cms) | Grants "permission to only access and make personal use of its RSS feeds" and forbids publishing or distributing "any portion" without consent. The project checked this quote. Claude's web tools refuse this domain, so it wasn't fetched again. | Both allowed. |
| Hindustan Times | `hindustantimes.com/feeds/rss/india-news/rssfeed.xml`, `/sitemap/today.xml`, `/sitemap/yesterday.xml` | unclear | [RSS page](https://www.hindustantimes.com/rss) | Not read. Claude's web tools refuse hindustantimes.com. | Both allowed. |
| Deccan Herald | `deccanherald.com/stories.rss`, `/news_sitemap.xml` | unclear | [DHIE terms](https://www.deccanherald.com/dhie/terms), [main terms](https://www.deccanherald.com/terms) | The page refused our fetch (403). Search snippets say: RSS for personal use. A feed may be offered to others only if it is viewed in a web browser, not used for commercial gain, has each headline linked to the full article, is credited to Deccan Herald, and isn't archived. The main terms bar data scraping, automated text extraction and AI training. **Verify by hand.** | Both allowed. Blocks GPTBot, ChatGPT-User, ClaudeBot, anthropic-ai, Google-Extended, CCBot, PerplexityBot and others. |
| NDTV | `feeds.feedburner.com/ndtvnews-india-news`, `/ndtvnews-top-stories`, `/ndtvnews-latest` | unclear | [RSS page](https://www.ndtv.com/rss) | Not read. Claude's web tools refuse ndtv.com. | Both allowed (FeedBurner's robots.txt). |
| News18 | `news18.com/commonfeeds/v1/eng/rss/india.xml`, `…/rss/politics.xml`, `…/sitemap/google-news/today.xml`, `…/yesterday.xml` | unclear | [RSS page](https://www.news18.com/rss/) | Not read. Claude's web tools refuse news18.com. | Both allowed. Blocks ClaudeBot, Claude-Web, GPTBot, CCBot, cohere-ai, Google-Extended and others. |
| India Today | `indiatoday.in/rss/1206514`, `/news-it-sitemap.xml` | unclear | [RSS page](https://www.indiatoday.in/rss) | Not read. Claude's web tools refuse indiatoday.in. | Both allowed. |
| Republic World | `republicworld.com/sitemaps/sitemaps-news.xml` | **personal-use-only** | [Policies and disclaimers](https://www.republicworld.com/policies-disclaimers) | Read. "a limited licence to access and make personal use of this site but not for commercial purposes." Copying or storing content "for other than personal purposes" is "expressly forbidden". Another clause says "We permit the use of materials on this website subject to due credit is given to SARG Global Digital Private Ltd", which conflicts with the first. RSS isn't mentioned. | Both allowed. Explicitly allows GPTBot, ClaudeBot, anthropic-ai and others. |
| Times Now | `timesnownews.com/google-news-sitemap-en.xml` | unclear | [terms](https://www.timesnownews.com/terms-conditions) (address not confirmed) | Not read. Claude's web tools refuse timesnownews.com. | Both allowed. |
| ABP Live | `news.abplive.com/google-news-sitemap.xml` | unclear | not located | Not read. Claude's web tools refuse abplive.com, for page fetches and for searches. | Both allowed. |
| India TV | `indiatvnews.com/news-sitemap.xml` | unclear | [RSS page](https://www.indiatvnews.com/rssfeed), [terms of use](https://www.indiatvnews.com/cms/terms-of-use) | The page refused our fetch (403). Search snippets say the RSS page offers feeds free for non-commercial use, unedited, with each item linked to the full article and credited to India TV, and withdrawable at any time. The search index marks that page as several years old. The general terms say "solely for your personal, non-commercial informational purposes". We read its news sitemap, not its RSS feeds, so the RSS licence may not cover us anyway. **Verify by hand.** | Both allowed. |
| NewsX | `newsx.com/sitemap/latest-sitemap.xml/` | **personal-use-only** | [Terms and conditions](https://www.newsx.com/terms-and-conditions/) | Read. "You may not use, copy, distribute, or modify any content without our express written permission." This is stricter than personal use. RSS isn't mentioned. | Both allowed. It names ClaudeBot, GPTBot, PerplexityBot and others but gives them no Disallow rule, so in effect it allows them. |
| DD News | `ddnews.gov.in/en/category/{national,international,states,business}/feed/` | **personal-use-only** | [Copyright policy](https://ddnews.gov.in/en/copyright-policy/), [hyperlinking policy](https://ddnews.gov.in/en/hyperlinking-policy/) | Read. "The contents of this website may NOT be copied, reproduced partially or fully, without due permission from DD News". "If referred to as a part of another publication, the source must be appropriately acknowledged." The hyperlinking policy says "Prior permission must be taken before hyperlinks are directed from any website/portal to this site." | **Couldn't reach robots.txt** from here (connection error, 27 Dec). When that happens, `collect.py` skips the feeds for that run. |
| OpIndia | `opindia.com/feed/`, `/sitemap-news.xml`, `/news-sitemap.xml` | **personal-use-only** | [Terms and conditions](https://www.opindia.com/terms-and-conditions/) | The page refused our fetch (403). Search snippets say public or commercial reuse needs written consent, and "Use of these properties or any other content on this site, except as provided in these terms and conditions or in the site content, is strictly prohibited." **Verify by hand.** | Both allowed. |
| Scroll | `feeds.feedburner.com/ScrollinArticles.rss`, `scroll.in/sitemap/news-sitemap.xml` | **personal-use-only** | [Terms](https://scroll.in/terms) | The page refused our fetch (403). Search snippets say the site, app and services are for personal, non-commercial use. An April 2022 copy on blog.scroll.in says the same, per its search snippet. **Verify by hand.** | Both allowed. |
| ThePrint | `theprint.in/googlenews.xml` | **personal-use-only** | [Terms of use](https://theprint.in/terms-of-use/) | Read. Section 4(a): "permission to access and make use of the ThePrint Platform only for non-commercial personal purposes". Publishing or distributing content needs "express prior written consent". Section 4(b) has conditions for content shown on other platforms: unaltered, linked back, not archived. Section 7.3: republication requests go to contact@theprint.in beforehand. RSS isn't mentioned. | Both allowed. |
| The Quint | `thequint.com/stories.rss`, `/sitemap/today`, `/sitemap/yesterday` | **personal-use-only** | [Terms and conditions](https://www.thequint.com/terms-and-conditions) | Read. "The Quint grants you permission to only access and make personal use of the Site". A copyright clause allows use "subject to due credit" that is non-commercial and "limited to personal or academic dissemination". Republication requests go to edteam@thequint.com. RSS isn't mentioned. | Both allowed. |
| BBC News | `feeds.bbci.co.uk/news/world/asia/india/rss.xml` | unclear | [News feeds page](https://www.bbc.co.uk/news/10628494) | Not read. Claude's web tools refuse bbc.co.uk and bbc.com. Search found only old versions of the feed terms (2005 to 2008), which required attribution. They say nothing about today. | Both allowed. |
| Al Jazeera | `aljazeera.com/xml/rss/all.xml`, `/news-sitemap.xml` | **personal-use-only** | [Terms and conditions](https://www.aljazeera.com/terms-and-conditions/) | Read. "In accessing the Service you agree that you do so only for your own personal, non-commercial use." No helping third parties "copy, reproduce, download, post, store, distribute" without "express prior written permission". Its robots.txt header says the same and also forbids "creating or providing archived or cached data sets containing our content to others" and automated scraping "without prior written permission". | Both allowed by the rules. Blocks anthropic-ai, ClaudeBot, Claude-Web, ChatGPT-User, GPTBot, PerplexityBot and others. See the header text above. |
| Deutsche Welle | `rss.dw.com/rdf/rss-en-asia`, `/rss-en-world` | unclear | [RSS page](https://www.dw.com/en/service/rss) | Not read. Claude's web tools refuse dw.com. A DW Akademie page points to [conditions of participation](http://www.dw.com/en/conditions-of-participation/a-16372765) as DW's terms. | Both allowed. |
| The Diplomat | `thediplomat.com/feed/` | unclear | [Syndication](https://thediplomat.com/syndication/), [terms of service](https://thediplomat.com/terms-of-service/), [terms of use and content licence](https://thediplomat.com/terms-of-use) | The pages refused our fetch (403). Search snippets say other websites may reproduce extracts of up to 200 words with a link back without asking. Full articles go through Tribune Content Agency. The terms of service say content is for personal, noncommercial use. The content licence allows access "strictly for human readership and standard web indexing" and bars AI-training scraping. **Verify by hand.** | Both allowed. Blocks GPTBot, CCBot, Google-Extended and anthropic-ai. |

**Paused:** Al Jazeera, since 2026-12-28, because its robots.txt forbids automated scraping and AI use without written
permission. An outlet with a `paused` note in `outlets.json` isn't collected, shown, labelled or in the API. If it
gives permission, remove the note, and update the outlet counts in `README.md` and `templates/compare.html`.

## What to do next

1. **Ask permission** from the nine personal-use-only outlets if the owner wants their headlines in the API: Times of
   India, Republic World, NewsX, DD News, OpIndia, Scroll, ThePrint, The Quint and Al Jazeera. Until one agrees, leave
   its status as it is. If one does agree, keep the written permission, set its status to `ok` and put the
   permission's date and wording in the note.
2. **Have a person read the terms** Claude couldn't open: The Hindu, Hindustan Times, NDTV, News18, India Today,
   Times Now, ABP Live, BBC News and Deutsche Welle. Then set each status. These outlets are in the API now only
   because nobody has read their terms. The owner may prefer to mark them personal-use-only until someone has.
3. **Verify the snippet-only results** against the live pages: Deccan Herald, India TV, The Diplomat, OpIndia and
   Scroll. Deccan Herald and India TV seem to license feeds for non-commercial display on conditions such as
   browser-only viewing, a link to the article, credit and no archiving. The API hands data to other servers, so a
   lawyer should say whether it meets those conditions. The Diplomat's 200-word extract rule looks closest to allowing
   headline-plus-link reuse, but its content licence limits automated access.
4. **Re-check these terms** every few months, and whenever an outlet is added. Update `checked` when you do.

### Contact routes the terms publish

| Outlet | Route | Where it's from |
|---|---|---|
| ThePrint | contact@theprint.in, before republishing | Terms of use, section 7.3 (read) |
| The Quint | edteam@thequint.com | Terms and conditions (read) |
| Al Jazeera | https://network.aljazeera.net/en/contact | robots.txt header (read) |
| Republic World | SARG Global Digital Private Ltd, Republic TV, Bombay Dyeing Mill compound, Wadia International Centre, Pandurang Budhkar Marg, Lower Parel, Mumbai 400025. The policy page gives this for "all communications and notices". | Policies and disclaimers (read) |
| India TV | mail@indiatvnews.com, for reprints and licensing | RSS page, search snippet only: verify |
| Deccan Herald | domainadmin@printersmysore.co.in | Terms, search snippet only: verify |
| The Diplomat | Tribune Content Agency, for full-article syndication | Syndication page, search snippet only: verify |
| DD News | The policies name no route. The site has a [contact page](https://ddnews.gov.in/en/contact-us/). | Hyperlinking policy (read) |
| NewsX | The terms name no route. The site navigation has a "Contact us" link. | Terms and conditions (read) |

None was found for Times of India, OpIndia or Scroll, or for the outlets whose terms weren't read.

## Beyond the API: for the owner to decide

This work changed only the API. These points came up and are outside what was changed:

- **The page.** The front page shows the same headlines and links, including those of the nine personal-use-only
  outlets. Times of India's terms forbid publishing or distributing "any portion" of its feeds without consent, and
  several others are similar. A lawyer should look at the public page too, not only the API.
- **Automated collection and AI labelling.** Al Jazeera's robots.txt header forbids automated scraping and data
  mining without written permission, and any use for AI or machine learning. Deccan Herald's main terms reportedly bar
  scraping, automated text extraction and AI training. The Diplomat's content licence reportedly allows only human
  reading and web indexing. `collect.py` reads only RSS feeds and news sitemaps, and `lean.py` sends headlines to
  Claude for labelling. Whether either fits these terms is a question for a lawyer.
- **Claude's web tools refuse ten of the outlets' domains:** thehindu.com, timesofindia.indiatimes.com, hindustantimes.com,
  ndtv.com, news18.com, indiatoday.in, timesnownews.com, abplive.com, dw.com and bbc.co.uk/bbc.com. This is
  separate from robots.txt, where all of them allow `Claude-User`. It may reflect a publisher's request to AI
  companies. It is worth knowing, because the headline labels come from Claude.
- **DD News asks for permission before anyone links to it.** The page links every headline to its article.
