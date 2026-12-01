-- Feeds that stopped publishing: last article age per feed.
SELECT
    cod_feed_id,
    dsc_feed_name,
    dtm_last_article,
    date_diff('day', dtm_last_article, {{ utc_now() }}) AS num_days_since_last_article,
    num_articles
FROM {{ ref('dim_feeds') }}
ORDER BY num_days_since_last_article DESC
