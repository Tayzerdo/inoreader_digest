-- How selective is each section's keyword list? Useful for tuning digest_keywords.csv.
WITH selection AS (

    SELECT *
    FROM {{ ref('fct_article_selection') }}

)

SELECT
    dsc_section_name,
    count(*) AS total_articles,
    count(*) FILTER (WHERE is_selected) AS selected_articles,
    count(*) FILTER (WHERE num_exclude_hits > 0) AS excluded_articles,
    ROUND(100.0 * count(*) FILTER (WHERE is_selected) / count(*), 2) AS pct_selected
FROM selection
GROUP BY dsc_section_name
