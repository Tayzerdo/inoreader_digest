-- Grain: one article per section. Every article an Inoreader rule tagged, and whether it was emailed.
WITH selection AS (

    SELECT *
    FROM {{ ref('int_article_sections') }}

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
    D.dtm_first_sent,
    D.cod_article_id IS NOT NULL AS is_delivered
FROM selection AS S
LEFT JOIN deliveries AS D
    ON S.cod_article_id = D.cod_article_id
