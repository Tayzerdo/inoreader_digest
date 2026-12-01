-- Grain: one article × section × matched keyword.
-- Whole-word, case-insensitive match: "ai" will not match "rain".
WITH article_sections AS (

    SELECT *
    FROM {{ ref('int_article_sections') }}

), keywords AS (

    SELECT
        *,
        '(^|[^\pL\pN_])' || {{ regex_escape('dsc_keyword') }} || '([^\pL\pN_]|$)' AS dsc_keyword_pattern
    FROM {{ ref('stg_seed_digest_keywords') }}

)

SELECT
    A.cod_article_id,
    A.dsc_section_name,
    K.dsc_keyword,
    K.dsc_rule_type
FROM article_sections AS A
INNER JOIN keywords AS K
    ON A.dsc_section_name = K.dsc_section_name
WHERE regexp_matches(A.dsc_search_text, K.dsc_keyword_pattern)
