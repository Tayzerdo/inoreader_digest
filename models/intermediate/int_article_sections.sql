-- Grain: one article per digest section it belongs to.
-- Sections = the tags currently in Inoreader (assigned by rules), in Inoreader's order.
-- A deleted tag disappears from the email; a new tag appears automatically.
WITH articles AS (

    SELECT *
    FROM {{ ref('stg_inoreader_articles') }}

), section_streams AS (

    SELECT
        cod_stream_id,
        dsc_tag_name AS dsc_section_name,
        num_tag_position AS num_section_order
    FROM {{ ref('stg_inoreader_tags') }}
    WHERE is_digest_section

)

SELECT
    A.cod_article_id,
    S.dsc_section_name,
    S.num_section_order,
    A.cod_stream_id,
    A.cod_feed_id,
    A.dsc_feed_name,
    A.dsc_title,
    A.dsc_article_url,
    A.dsc_content_text,
    A.dtm_published,
    A.dtm_crawled,
    lower(coalesce(A.dsc_title, '') || ' ' || coalesce(A.dsc_content_text, '')) AS dsc_search_text
FROM articles AS A
INNER JOIN section_streams AS S
    ON A.cod_stream_id = S.cod_stream_id
QUALIFY row_number() OVER (
    PARTITION BY A.cod_article_id, S.dsc_section_name
    ORDER BY A.dtm_crawled
) = 1
