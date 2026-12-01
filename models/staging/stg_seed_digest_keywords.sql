SELECT DISTINCT
    trim(dsc_section_name) AS dsc_section_name,
    lower(trim(dsc_keyword)) AS dsc_keyword,
    lower(trim(dsc_rule_type)) AS dsc_rule_type
FROM {{ ref('digest_keywords') }}
WHERE trim(coalesce(dsc_keyword, '')) <> ''
