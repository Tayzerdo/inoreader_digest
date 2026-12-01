-- Grain: one article per section, with the filter decision.
WITH article_sections AS (

    SELECT *
    FROM {{ ref('int_article_sections') }}

), section_rules AS (

    SELECT
        dsc_section_name,
        count(*) FILTER (WHERE dsc_rule_type = 'include') AS num_include_rules
    FROM {{ ref('stg_seed_digest_keywords') }}
    GROUP BY dsc_section_name

), matches AS (

    SELECT
        cod_article_id,
        dsc_section_name,
        count(DISTINCT dsc_keyword) FILTER (WHERE dsc_rule_type = 'include') AS num_include_hits,
        count(DISTINCT dsc_keyword) FILTER (WHERE dsc_rule_type = 'exclude') AS num_exclude_hits,
        string_agg(DISTINCT dsc_keyword, ', ') FILTER (WHERE dsc_rule_type = 'include') AS dsc_matched_keywords,
        string_agg(DISTINCT dsc_keyword, ', ') FILTER (WHERE dsc_rule_type = 'exclude') AS dsc_excluded_by
    FROM {{ ref('int_article_keyword_matches') }}
    GROUP BY ALL

)

SELECT
    A.* EXCLUDE (dsc_search_text),
    coalesce(M.num_include_hits, 0) AS num_include_hits,
    coalesce(M.num_exclude_hits, 0) AS num_exclude_hits,
    M.dsc_matched_keywords,
    M.dsc_excluded_by,
    (
        coalesce(M.num_exclude_hits, 0) = 0
        AND (coalesce(R.num_include_rules, 0) = 0 OR coalesce(M.num_include_hits, 0) > 0)
    ) AS is_selected
FROM article_sections AS A
LEFT JOIN matches AS M
    ON A.cod_article_id = M.cod_article_id
    AND A.dsc_section_name = M.dsc_section_name
LEFT JOIN section_rules AS R
    ON A.dsc_section_name = R.dsc_section_name
