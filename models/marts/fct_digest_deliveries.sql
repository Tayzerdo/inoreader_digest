-- Grain: one article delivered in one run.
WITH deliveries AS (

    SELECT *
    FROM {{ ref('stg_inoreader_digest_deliveries') }}

), summaries AS (

    SELECT *
    FROM {{ ref('stg_inoreader_article_summaries') }}

)

SELECT
    D.cod_run_id,
    D.dtm_sent,
    D.cod_article_id,
    D.dsc_section_name,
    S.dsc_summary_model,
    S.dsc_summary_language
FROM deliveries AS D
LEFT JOIN summaries AS S
    ON D.cod_article_id = S.cod_article_id
QUALIFY row_number() OVER (
    PARTITION BY D.cod_run_id, D.cod_article_id
    ORDER BY S.dtm_summarized DESC NULLS LAST
) = 1
