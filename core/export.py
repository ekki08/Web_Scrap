"""Export the dashboard data from PostgreSQL to CSV, e.g. for Tableau Public.

Run from the project root:
    python -m core.export
"""
import argparse
import csv
import os
from datetime import date

from core import PROJECT_ROOT
from core.config import load_config
from core.db_storage import PostgresStorage

DEFAULT_OUT_DIR = os.path.join(PROJECT_ROOT, "dashboard_data")

# pct_pages is left out on purpose: averaging it gives wrong totals. Calculate
# SUM(pages_with_keyword) / SUM(pages_checked) in the dashboard instead.
DAILY_SQL = """
SELECT crawl_date, domain, keyword, pages_checked, pages_with_keyword, mentions
FROM keyword_daily
WHERE crawl_date >= %s
ORDER BY crawl_date, domain, keyword
"""

# Titles and links only. Article text stays in the database, because a published
# dashboard should link to the source instead of republishing it.
ARTICLES_SQL = """
SELECT m.scrape_date AS crawl_date, m.domain, m.keyword, m.title, m.url, m.mention_count
FROM keyword_mentions m
JOIN crawl_log l
  ON l.url = m.url AND l.keyword = m.keyword AND l.crawl_date = m.scrape_date
 AND l.status = 'ok' AND m.scraped_at >= l.crawled_at
WHERE m.scrape_date >= %s
ORDER BY m.scrape_date, m.domain, m.keyword, m.mention_count DESC, m.url
"""


def export(db, since, out_dir=DEFAULT_OUT_DIR):
    """Write keyword_daily.csv and articles.csv; return {path: number of rows}."""
    os.makedirs(out_dir, exist_ok=True)
    written = {}
    for name, sql in (("keyword_daily.csv", DAILY_SQL), ("articles.csv", ARTICLES_SQL)):
        with db.connect().cursor() as cur:
            cur.execute(sql, (since,))
            header = [column[0] for column in cur.description]
            rows = cur.fetchall()
        path = os.path.join(out_dir, name)
        # utf-8-sig so Excel also shows accented titles correctly
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        written[path] = len(rows)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description="Export dashboard data from PostgreSQL to CSV.")
    ap.add_argument("--since", type=date.fromisoformat,
                    help='first day to export, YYYY-MM-DD (default: "dashboard_start" in keywords.json)')
    args = ap.parse_args(argv)
    since = args.since or load_config()["dashboard_start"]

    db = PostgresStorage()
    try:
        for path, rows in export(db, since).items():
            print(f"{rows} row(s) -> {path}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
