WITH source AS (

    SELECT *
    FROM {{ source('inoreader_raw', 'digest_deliveries') }}

)

SELECT
    article_id AS cod_article_id,
    section_name AS dsc_section_name,
    recipients AS dsc_recipients,
    sent_at AS dtm_sent,
    run_id AS cod_run_id
FROM source
