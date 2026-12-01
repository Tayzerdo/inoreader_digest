-- Grain: one Inoreader feed (origin of articles).
WITH articles AS (

    SELECT *
    FROM {{ ref('stg_inoreader_articles') }}

)

SELECT
    cod_feed_id,
    arg_max(dsc_feed_name, dtm_crawled) AS dsc_feed_name,
    arg_max(dsc_feed_url, dtm_crawled) AS dsc_feed_url,
    min(dtm_published) AS dtm_first_article,
    max(dtm_published) AS dtm_last_article,
    count(DISTINCT cod_article_id) AS num_articles
FROM articles
WHERE cod_feed_id IS NOT NULL
GROUP BY cod_feed_id
