# Web Scraping Project — Keyword News Crawler

[![Tests](https://github.com/ekki08/Web_Scrap/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ekki08/Web_Scrap/actions/workflows/tests.yml)

A small, modular Python crawler that walks news/finance websites and records
every page that mentions a keyword (for example *"Trump"*, *"interest rate"*),
together with the matching paragraphs.

## Features

- **Same-site breadth-first crawl** from one or more start URLs, with a
  `max_pages` limit. `www.` and non-`www.` count as the same site.
- **Fair between sites**: the crawler takes turns, so with several start URLs the page
  limit is shared instead of being used up by the first site.
- **Articles first**: links that look like articles (a date or a long headline in the
  address) are opened before menu pages.
- **Polite by default**: checks `robots.txt`, uses an honest User-Agent and
  waits a configurable delay between requests.
- **Retries that make sense**: network errors and 429/5xx responses are retried
  with backoff; other 4xx errors (401, 403, 404) are not retried, since a
  retry would get the same error.
- **Whole-word matching in real content only**: the headline and paragraphs count,
  menus, sidebars and footers do not (`trump` does not match `trumpet`).
- **Topics with several wordings**: "Fed" can cover both `Fed` and `Federal Reserve`.
- **Daily de-duplication**: each page is remembered together with the keywords it
  was checked for. Running again the same day skips pages already checked for all
  of your keywords (and keeps crawling from the links found on them, so every run
  reaches new pages). If you add or change a keyword, pages are re-checked
  automatically. Use `--recrawl` to ignore the history completely.
- **One CSV file per run** in `wb_storage/<YYYY-MM-DD>/`, with optional JSON copies
  (`--json`) or one file per keyword (`--split`), plus a run log in `logs/`.
- **Optional PostgreSQL storage** with one row per URL, keyword and day, ready for
  SQL analysis or a dashboard.
- **Offline test suite** (pytest) using fake HTTP sessions, so tests never hit
  the network.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Choose what to look for by editing **`keywords.json`** (no code changes needed):

```json
{
  "keywords": [
    "Trump",
    {"name": "Interest rate", "match": ["interest rate", "interest rates"]},
    {"name": "Fed", "match": ["Fed", "Federal Reserve"], "case_sensitive": true}
  ],
  "start_urls": ["https://www.foxbusiness.com/", "https://www.cnbc.com/"],
  "skip_paths": ["/personal-finance/"],
  "max_pages": 150,
  "delay": 1.0
}
```

An entry is either a plain word or a topic: `name` is what appears in the results,
`match` lists the wordings counted together, and `case_sensitive` (optional) keeps
`Fed` from matching "fed up". Topics can be added or removed at any time. Changing the
wordings of an existing topic makes its earlier numbers not directly comparable.

`skip_paths` lists site sections to leave out, such as evergreen guides that would
distort news counts. It applies to links the crawler finds, not to `start_urls`.

All keywords are checked during **one crawl**, so each page is fetched only once
however many keywords you track. Then run from the project root:

```powershell
# Use keywords.json
python -m spiders.keyword_spider

# Save to PostgreSQL as well
python -m spiders.keyword_spider --db

# One-off override without editing the file
python -m spiders.keyword_spider --keyword "gold price" oil --max-pages 30

# All options
python -m spiders.keyword_spider --help
```

| Option | Default | Meaning |
|---|---|---|
| `--config` | `keywords.json` | config file to use |
| `--keyword` | from config | one or more keywords or topic names (overrides the config) |
| `--urls` | from config | start URLs; crawling stays on these sites |
| `--max-pages` | from config (50) | maximum pages fetched per run |
| `--delay` | from config (1.0) | seconds between requests |
| `--no-follow` | off | fetch only the start URLs |
| `--recrawl` | off | ignore today's history and check every page again |
| `--debug` | off | print each item as it is found |
| `--db` | off | also save results to PostgreSQL (settings from `.env`) |
| `--json` | off | also save a JSON copy of each CSV file |
| `--split` | off | save one file per keyword instead of one file per run |

## Output

Each run saves **one CSV file** with every match, named after the time the run
finished. The `keyword` column tells the matches apart, so you can filter one file
instead of opening many small ones.

| Run | File |
|---|---|
| one keyword | `trump_101430.csv` |
| several keywords | `mentions_101430.csv` |
| several keywords with `--split` | `trump_101430.csv`, `interest_rate_101430.csv`, ... |

Files go to `wb_storage/<YYYY-MM-DD>/`. Add `--json` for a JSON copy of each CSV.
A run with no matches writes no file. The same folder holds `_scraped_urls.json`,
the history of pages checked that day.

When you add a keyword and run again the same day, re-checked pages are matched
against all of your keywords, so the new file can repeat matches from an earlier
run. PostgreSQL updates the existing row instead of adding a duplicate.

Each page + keyword match becomes one record (a page mentioning two keywords gives
two records):

| Field | Description |
|---|---|
| `scraped_at` | timestamp of the fetch |
| `url`, `domain`, `title` | where the match was found |
| `keyword`, `count` | keyword and number of whole-word hits in the headline and paragraphs |
| `paragraphs` | up to 5 paragraphs containing the keyword (joined with ` \| ` in CSV) |

At the end of each run the log shows, per site, how many pages were read, matched,
failed or blocked, which makes sites that refuse crawlers easy to spot. It ends with
a summary: pages fetched, items found,
failures, pages blocked by `robots.txt`, pages skipped because they were
already checked today for all of your keywords, and invalid start URLs.

## Saving to PostgreSQL

1. Create a database (for example `web_scrap`).
2. Copy `.env.example` to `.env` and put in your connection details.
   `.env` is git-ignored, so your password stays on your machine.
3. Run with `--db`:

```powershell
python -m spiders.keyword_spider --db
```

On the first run the table `keyword_mentions` is created automatically
(see `sql/schema.sql`). There is one row per **url + keyword + day**:
scraping the same page again on the same day updates that row instead of
adding a duplicate. The CSV file is still written, and if the database
save fails the file is kept and the error is logged.

Every visited page is also logged in `crawl_log`, even without a match, so "not
mentioned" can be told apart from "not checked". The view `keyword_daily` combines both
tables into one row per **day + site + keyword** with `pages_checked`,
`pages_with_keyword`, `pct_pages` and `mentions`. Use it for dashboards: a percentage
stays comparable when the number of pages changes. When combining sites or days, divide
the summed columns instead of averaging `pct_pages`.

Use `--db` on every run. Pages checked without it are remembered as done for the day
and would be missing from the database.

`sql/example_queries.sql` has ready-to-use queries: the latest rows, the daily
trend per keyword, the top sites, the matching paragraphs unpacked from JSONB, the
share of pages per keyword, and which sites fail or block the crawler.

## Dashboard data (Tableau Public)

Tableau Public reads files, not PostgreSQL, so export the data first:

```powershell
python -m core.export
```

This writes two files to `dashboard_data/`:

- `keyword_daily.csv`: pages checked and pages with the keyword, per day, site and keyword
- `articles.csv`: titles and links of the matching pages

`dashboard_start` in `keywords.json` sets the first day to include. In the dashboard,
calculate the share as `SUM(pages_with_keyword) / SUM(pages_checked)`.

## Project layout

```
.github/workflows/    automatic tests on GitHub Actions
keywords.json         what to look for: keywords, start URLs, limits
.env.example          template for your PostgreSQL connection (copy to .env)
core/
  config.py           reads keywords.json
  Logger_manager.py   console + file logging
  request_manager.py  HTTP session, delay, retries, robots.txt, proxy rotation
  parser.py           HTML parsing, link extraction, keyword matching, URL validation
  scheduler.py        URL queue that takes turns between sites and never repeats a URL
  storage.py          dated CSV (and optional JSON) output and daily history (keywords and links per page)
  export.py           CSV export for dashboards
  db_storage.py       PostgreSQL tables, dashboard view and upserts
sql/                  schema and example analysis queries
spiders/
  keyword_spider.py   BaseSpider (crawl loop) and KeywordSpider, plus the CLI
tests/                offline pytest suite
```

To build a new spider, subclass `BaseSpider` and implement
`parse(html, url)`, returning `None`, one dict, or a list of dicts. If it searches
for keywords, also override `tracked_keywords()` so that pages are re-checked when
the keywords change. The result file is named after the spider.

## Tests

pytest is already in `requirements.txt`, so just run:

```powershell
python -m pytest -q
```

GitHub Actions runs the same tests on Python 3.11, 3.12 and 3.13 for every pull
request and every push to `main` (see `.github/workflows/tests.yml`).

## Notes

- Some sites block automated clients or sit behind a paywall (for example Reuters
  returns HTTP 401). The crawler logs these and moves on rather than trying to get
  around them, so prefer sites that allow crawling in `start_urls`.
- Matching is a whole-word phrase match, so `yield` will not match "yields". List each
  wording you care about under `match`.
- Text that a site loads with JavaScript is not visible to the crawler.
- `logs/`, `wb_storage/` and `dashboard_data/` are git-ignored.
