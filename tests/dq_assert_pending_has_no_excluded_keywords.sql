-- Exclude rules always win over include rules.
SELECT P.cod_article_id, M.dsc_keyword
FROM {{ ref('mart_digest_pending') }} AS P
INNER JOIN {{ ref('int_article_keyword_matches') }} AS M
    ON P.cod_article_id = M.cod_article_id
    AND P.dsc_section_name = M.dsc_section_name
WHERE M.dsc_rule_type = 'exclude'
