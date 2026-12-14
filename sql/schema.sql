-- Table used by core/db_storage.py (created automatically on first --db run).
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
