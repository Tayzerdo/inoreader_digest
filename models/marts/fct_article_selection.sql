-- Grain: one article per section. Analytical history of every filter decision and delivery.
WITH selection AS (

    SELECT *
    FROM {{ ref('int_article_selection') }}

), deliveries AS (

    SELECT
        cod_article_id,
        min(dtm_sent) AS dtm_first_sent
    FROM {{ ref('stg_inoreader_digest_deliveries') }}
    GROUP BY cod_article_id

)

SELECT
    S.cod_article_id,
    S.dsc_section_name,
    S.cod_feed_id,
    S.dsc_title,
    S.dsc_article_url,
    S.dtm_published,
    S.dtm_crawled,
    S.num_include_hits,
    S.num_exclude_hits,
    S.dsc_matched_keywords,
    S.dsc_excluded_by,
    S.is_selected,
    D.dtm_first_sent,
    D.cod_article_id IS NOT NULL AS is_delivered
FROM selection AS S
LEFT JOIN deliveries AS D
    ON S.cod_article_id = D.cod_article_id
