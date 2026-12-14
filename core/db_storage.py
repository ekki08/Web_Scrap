"""Save scraped items into PostgreSQL.

Connection settings come from environment variables (put them in a `.env`
file in the project root; see `.env.example`):

    DATABASE_URL=postgresql://user:password@localhost:5432/web_scrap
or the standard libpq variables:
    PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD
"""
import json
import os
from datetime import datetime

from core import PROJECT_ROOT

TABLE = "keyword_mentions"

SCHEMA_SQL = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    id            BIGSERIAL PRIMARY KEY,
    scraped_at    TIMESTAMP   NOT NULL,
    scrape_date   DATE        NOT NULL,
    url           TEXT        NOT NULL,
    domain        TEXT        NOT NULL,
    title         TEXT,
    keyword       TEXT        NOT NULL,
    mention_count INTEGER     NOT NULL,
    paragraphs    JSONB       NOT NULL DEFAULT '[]'::jsonb,
    CONSTRAINT uq_{TABLE}_url_keyword_day UNIQUE (url, keyword, scrape_date)
);
CREATE INDEX IF NOT EXISTS idx_{TABLE}_keyword_date ON {TABLE} (keyword, scrape_date);
CREATE INDEX IF NOT EXISTS idx_{TABLE}_domain ON {TABLE} (domain);
"""

# One row per (url, keyword, day). Re-scraping the same page on the same day
# updates the row instead of creating a duplicate.
UPSERT_SQL = f"""
INSERT INTO {TABLE}
    (scraped_at, scrape_date, url, domain, title, keyword, mention_count, paragraphs)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
ON CONFLICT (url, keyword, scrape_date) DO UPDATE SET
    scraped_at    = EXCLUDED.scraped_at,
    domain        = EXCLUDED.domain,
    title         = EXCLUDED.title,
    mention_count = EXCLUDED.mention_count,
    paragraphs    = EXCLUDED.paragraphs
"""


def load_env():
    """Load `.env` from the project root if python-dotenv is installed."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return False
    return load_dotenv(os.path.join(PROJECT_ROOT, ".env"))


def decode_server_message(raw):
    """Best-effort decode of a non-UTF-8 server error message."""
    if isinstance(raw, str):
        return raw.strip()
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").strip()


def item_to_row(item):
    """Convert one spider item (dict) into the tuple UPSERT_SQL expects."""
    scraped_at = item.get("scraped_at") or datetime.now().isoformat(timespec="seconds")
    if isinstance(scraped_at, str):
        scraped_at = datetime.fromisoformat(scraped_at)
    return (
        scraped_at,
        scraped_at.date(),
        item["url"],
        item.get("domain", ""),
        item.get("title"),
        item["keyword"],
        int(item.get("count", 0)),
        json.dumps(item.get("paragraphs", []), ensure_ascii=False),
    )


class PostgresStorage:
    def __init__(self, dsn=None, connect=None):
        """
        :param dsn: connection string; defaults to $DATABASE_URL, and when that is
                    empty libpq reads PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD
        :param connect: injectable connect function (used by tests)
        """
        load_env()
        self.dsn = dsn if dsn is not None else os.getenv("DATABASE_URL", "")
        if connect is None:
            import psycopg2  # imported here so CSV-only runs don't need it
            connect = psycopg2.connect
        self._connect = connect
        self.conn = None

    def connect(self):
        if self.conn is None:
            try:
                self.conn = self._connect(self.dsn)
            except UnicodeDecodeError as e:
                # On Windows, PostgreSQL installed with a non-English locale sends
                # its error message (e.g. "password authentication failed") in the
                # local code page, and psycopg2 crashes trying to read it as UTF-8.
                # Decode it ourselves so the real reason is visible.
                raise ConnectionError(
                    "Could not connect to PostgreSQL. Server said: "
                    + decode_server_message(e.object)
                    + "\n(Usually a wrong password in .env or a database name that "
                    "doesn't exist. Tip: set lc_messages = 'C' in postgresql.conf "
                    "to get English error messages.)"
                ) from None
        return self.conn

    def ensure_schema(self):
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
        conn.commit()

    def save_items(self, items):
        """Upsert all items in one transaction. Returns the number of rows written."""
        rows = [item_to_row(i) for i in items]
        if not rows:
            return 0
        conn = self.connect()
        try:
            with conn.cursor() as cur:
                cur.executemany(UPSERT_SQL, rows)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return len(rows)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None
