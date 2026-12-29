-- Tables and view used by core/db_storage.py (created automatically on a --db run).
CREATE TABLE IF NOT EXISTS keyword_mentions (
    id            BIGSERIAL PRIMARY KEY,
    scraped_at    TIMESTAMP   NOT NULL,
    scrape_date   DATE        NOT NULL,
    url           TEXT        NOT NULL,
    domain        TEXT        NOT NULL,
    title         TEXT,
    keyword       TEXT        NOT NULL,
    mention_count INTEGER     NOT NULL,
    paragraphs    JSONB       NOT NULL DEFAULT '[]'::jsonb,
    CONSTRAINT uq_keyword_mentions_url_keyword_day UNIQUE (url, keyword, scrape_date)
);
CREATE INDEX IF NOT EXISTS idx_keyword_mentions_keyword_date ON keyword_mentions (keyword, scrape_date);
CREATE INDEX IF NOT EXISTS idx_keyword_mentions_domain ON keyword_mentions (domain);

-- Every page visited, once per keyword it was checked for, matched or not. This is what
-- separates "the keyword was not mentioned" from "the page was not checked".
CREATE TABLE IF NOT EXISTS crawl_log (
    id         BIGSERIAL PRIMARY KEY,
    crawled_at TIMESTAMP NOT NULL,
    crawl_date DATE      NOT NULL,
    url        TEXT      NOT NULL,
    domain     TEXT      NOT NULL,
    keyword    TEXT      NOT NULL,
    status     TEXT      NOT NULL CHECK (status IN ('ok', 'failed', 'blocked')),
    CONSTRAINT uq_crawl_log_url_keyword_day UNIQUE (url, keyword, crawl_date)
);

-- One row per day + site + keyword, ready for a dashboard.
CREATE OR REPLACE VIEW keyword_daily AS
SELECT l.crawl_date, l.domain, l.keyword,
       COUNT(*)                                        AS pages_checked,
       COUNT(m.id)                                     AS pages_with_keyword,
       ROUND(100.0 * COUNT(m.id) / COUNT(*), 1)        AS pct_pages,
       COALESCE(SUM(m.mention_count), 0)               AS mentions
FROM crawl_log l
LEFT JOIN keyword_mentions m
       ON m.url = l.url AND m.keyword = l.keyword AND m.scrape_date = l.crawl_date
      AND m.scraped_at >= l.crawled_at  -- only matches found by the latest check
WHERE l.status = 'ok'
GROUP BY l.crawl_date, l.domain, l.keyword;
