-- Grain: one article to include in the next email. Read by delivery/send_digest.py.
-- Window: everything that reached Inoreader since the last email was sent
-- (Mon/Wed/Fri schedule -> ~72h on Monday, ~48h on Wednesday and Friday).
-- First run: last digest_first_run_lookback_hours. Never more than digest_max_lookback_hours.
-- Rules: tagged by an Inoreader rule, never delivered before, only in its
-- highest-priority section, and capped per section.
WITH selection AS (

    SELECT *
    FROM {{ ref('int_article_selection') }}
    WHERE is_selected

), deliveries AS (

    SELECT *
    FROM {{ ref('stg_inoreader_digest_deliveries') }}

), send_window AS (

    SELECT
        greatest(
            coalesce(
                -- 1h overlap catches articles that arrived during the previous run;
                -- the delivery log still prevents anything being sent twice.
                max(dtm_sent) - INTERVAL '1 hour',
                {{ utc_now() }} - INTERVAL '{{ var("digest_first_run_lookback_hours") }} hours'
            ),
            {{ utc_now() }} - INTERVAL '{{ var("digest_max_lookback_hours") }} hours'
        ) AS dtm_window_start,
        {{ utc_now() }} AS dtm_window_end
    FROM deliveries

), candidates AS (

    SELECT
        S.*,
        W.dtm_window_start,
        W.dtm_window_end
    FROM selection AS S
    CROSS JOIN send_window AS W
    LEFT JOIN (SELECT DISTINCT cod_article_id FROM deliveries) AS D
        ON S.cod_article_id = D.cod_article_id
    WHERE D.cod_article_id IS NULL
      AND coalesce(S.dtm_crawled, S.dtm_published) >= W.dtm_window_start
    QUALIFY row_number() OVER (
        PARTITION BY S.cod_article_id
        ORDER BY S.num_section_order, S.dsc_section_name
    ) = 1

), ranked AS (

    SELECT
        *,
        row_number() OVER (
            PARTITION BY dsc_section_name
            ORDER BY num_include_hits DESC, coalesce(dtm_published, dtm_crawled) DESC
        ) AS num_section_rank
    FROM candidates

)

SELECT
    cod_article_id,
    dsc_section_name,
    num_section_order,
    num_section_rank,
    dsc_title,
    dsc_feed_name,
    dsc_article_url,
    dsc_content_text,
    dsc_matched_keywords,
    dtm_published,
    dtm_window_start,
    dtm_window_end
FROM ranked
WHERE num_section_rank <= {{ var('digest_max_articles_per_section') }}
