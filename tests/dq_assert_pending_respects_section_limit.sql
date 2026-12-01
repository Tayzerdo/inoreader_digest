SELECT
    dsc_section_name,
    count(*) AS num_articles
FROM {{ ref('mart_digest_pending') }}
GROUP BY dsc_section_name
HAVING count(*) > {{ var('digest_max_articles_per_section') }}
