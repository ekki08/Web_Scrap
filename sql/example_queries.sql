-- 1. Latest rows
SELECT scraped_at, domain, title, keyword, mention_count, url
FROM keyword_mentions
ORDER BY scraped_at DESC
LIMIT 20;

-- 2. Daily trend per keyword: pages mentioning it and total mentions
SELECT scrape_date, keyword,
       COUNT(*)           AS pages,
       SUM(mention_count) AS mentions
FROM keyword_mentions
GROUP BY scrape_date, keyword
ORDER BY scrape_date, keyword;

-- 3. Which sites mention a keyword the most
SELECT domain, COUNT(*) AS pages, SUM(mention_count) AS mentions
FROM keyword_mentions
WHERE keyword = 'Trump'
GROUP BY domain
ORDER BY mentions DESC;

-- 4. Read the matching paragraphs (JSONB array -> one row per paragraph)
SELECT k.scrape_date, k.domain, p.paragraph
FROM keyword_mentions k
CROSS JOIN LATERAL jsonb_array_elements_text(k.paragraphs) AS p(paragraph)
WHERE k.keyword = 'Trump'
ORDER BY k.scrape_date DESC;

-- 5. Share of checked pages that mention each keyword, per day (all sites together)
SELECT crawl_date, keyword,
       SUM(pages_checked)      AS pages_checked,
       SUM(pages_with_keyword) AS pages_with_keyword,
       ROUND(100.0 * SUM(pages_with_keyword) / SUM(pages_checked), 1) AS pct_pages
FROM keyword_daily
GROUP BY crawl_date, keyword
ORDER BY crawl_date, keyword;

-- 6. Which sites let us read their pages, and which fail or block us
SELECT domain,
       COUNT(DISTINCT url) FILTER (WHERE status = 'ok')      AS ok,
       COUNT(DISTINCT url) FILTER (WHERE status = 'failed')  AS failed,
       COUNT(DISTINCT url) FILTER (WHERE status = 'blocked') AS blocked
FROM crawl_log
GROUP BY domain
ORDER BY ok DESC;
