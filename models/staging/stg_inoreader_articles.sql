WITH source AS (

    SELECT *
    FROM {{ source('inoreader_raw', 'articles') }}

), renamed AS (

    SELECT
        article_id AS cod_article_id,
        stream_id AS cod_stream_id,
        trim(title) AS dsc_title,
        url AS dsc_article_url,
        nullif(trim(author), '') AS dsc_author,
        origin_stream_id AS cod_feed_id,
        trim(origin_title) AS dsc_feed_name,
        origin_html_url AS dsc_feed_url,
        {{ epoch_to_utc('published') }} AS dtm_published,
        {{ epoch_to_utc('crawl_time_msec / 1000') }} AS dtm_crawled,
        summary_html AS dsc_content_html,
        trim(
            regexp_replace(
                regexp_replace(
                    replace(replace(replace(
                        regexp_replace(coalesce(summary_html, ''), '<[^>]+>', ' ', 'g'),
                    '&nbsp;', ' '), '&amp;', '&'), '&quot;', '"'),
                '\s+', ' ', 'g'),
            ' ([,.;:!?])', '\1', 'g')
        ) AS dsc_content_text,
        loaded_at AS dtm_loaded
    FROM source

)

SELECT *
FROM renamed
QUALIFY row_number() OVER (
    PARTITION BY cod_article_id, cod_stream_id
    ORDER BY dtm_loaded DESC
) = 1
