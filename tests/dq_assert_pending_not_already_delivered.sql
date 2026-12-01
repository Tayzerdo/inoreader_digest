-- An article must never be emailed twice.
SELECT P.cod_article_id
FROM {{ ref('mart_digest_pending') }} AS P
INNER JOIN {{ ref('stg_inoreader_digest_deliveries') }} AS D
    ON P.cod_article_id = D.cod_article_id
