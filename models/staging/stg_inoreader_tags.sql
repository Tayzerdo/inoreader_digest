WITH source AS (

    SELECT *
    FROM {{ source('inoreader_raw', 'inoreader_tags') }}

)

SELECT
    stream_id AS cod_stream_id,
    trim(tag_name) AS dsc_tag_name,
    lower(tag_type) AS dsc_tag_type,
    num_position AS num_tag_position,
    lower(tag_type) = 'tag' AS is_digest_section,
    loaded_at AS dtm_loaded
FROM source
