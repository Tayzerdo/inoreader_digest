WITH source AS (

    SELECT *
    FROM {{ source('inoreader_raw', 'article_summaries') }}

)

SELECT
    article_id AS cod_article_id,
    summary AS dsc_summary,
    model AS dsc_summary_model,
    language AS dsc_summary_language,
    summarized_at AS dtm_summarized
FROM source
QUALIFY row_number() OVER (
    PARTITION BY article_id, language
    ORDER BY summarized_at DESC
) = 1
