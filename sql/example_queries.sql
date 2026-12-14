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
