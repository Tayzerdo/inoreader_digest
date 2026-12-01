"""DDL for the raw schema. Created up front so dbt sources always exist."""
import duckdb

RAW_DDL = [
    "CREATE SCHEMA IF NOT EXISTS raw",
    """
    CREATE TABLE IF NOT EXISTS raw.articles (
        article_id        VARCHAR,
        stream_id         VARCHAR,
        title             VARCHAR,
        url               VARCHAR,
        author            VARCHAR,
        origin_stream_id  VARCHAR,
        origin_title      VARCHAR,
        origin_html_url   VARCHAR,
        published         BIGINT,
        updated           BIGINT,
        crawl_time_msec   BIGINT,
        summary_html      VARCHAR,
        categories        VARCHAR,
        raw_json          VARCHAR,
        loaded_at         TIMESTAMP,
        run_id            VARCHAR
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS raw.inoreader_tags (
        stream_id     VARCHAR,
        tag_name      VARCHAR,
        tag_type      VARCHAR,
        num_position  INTEGER,
        loaded_at     TIMESTAMP,
        run_id        VARCHAR
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS raw.article_summaries (
        article_id      VARCHAR,
        summary         VARCHAR,
        model           VARCHAR,
        language        VARCHAR,
        summarized_at   TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS raw.digest_deliveries (
        article_id    VARCHAR,
        section_name  VARCHAR,
        recipients    VARCHAR,
        sent_at       TIMESTAMP,
        run_id        VARCHAR
    )
    """,
]


def ensure_raw_tables(conn: duckdb.DuckDBPyConnection) -> None:
    for stmt in RAW_DDL:
        conn.execute(stmt)
