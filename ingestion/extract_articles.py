"""Extract the current Inoreader tags and the new articles in each of them.

1. Snapshot every folder/tag into raw.inoreader_tags. Each TAG becomes an email
   section, so creating, renaming or deleting a tag (or the rule that assigns it)
   in Inoreader changes the email automatically. No seed file to maintain.
2. Append new articles for every tag to raw.articles.

Run:  python -m ingestion.extract_articles
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from ingestion.config import DUCKDB_PATH, load_secrets
from ingestion.inoreader_client import InoreaderClient, StreamNotFound, item_to_row
from ingestion.raw_tables import ensure_raw_tables

log = logging.getLogger("extract_articles")

INITIAL_LOOKBACK_HOURS = int(os.getenv("INITIAL_LOOKBACK_HOURS", "72"))  # Fri → Mon
MAX_ITEMS_PER_STREAM = 1000  # 10 API requests max per stream; busy tags get 300+ in 3 days
OVERLAP_SECONDS = 3600  # re-read the last hour; duplicates are skipped on insert


def section_stream_ids(tags: list[dict]) -> list[str]:
    """Tags (not folders) are the digest sections."""
    return [t["stream_id"] for t in tags if t["type"] == "tag"]


def load_tags(conn: duckdb.DuckDBPyConnection, tags: list[dict], run_id: str) -> None:
    """Replace the snapshot: raw.inoreader_tags always mirrors Inoreader right now."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    conn.execute("DELETE FROM raw.inoreader_tags")
    if tags:
        conn.executemany(
            "INSERT INTO raw.inoreader_tags VALUES (?, ?, ?, ?, ?, ?)",
            [[t["stream_id"], t["name"], t["type"], t["position"], now, run_id] for t in tags],
        )


def since_for_stream(conn: duckdb.DuckDBPyConnection, stream_id: str) -> int:
    """Incremental watermark: newest crawl time already loaded for this stream."""
    last_msec = conn.execute(
        "SELECT max(crawl_time_msec) FROM raw.articles WHERE stream_id = ?", [stream_id]
    ).fetchone()[0]
    if last_msec:
        return int(last_msec // 1000) - OVERLAP_SECONDS
    return int(time.time()) - INITIAL_LOOKBACK_HOURS * 3600


def load_articles(conn: duckdb.DuckDBPyConnection, rows: list[tuple]) -> int:
    if not rows:
        return 0
    conn.execute("CREATE OR REPLACE TEMP TABLE articles_batch AS SELECT * FROM raw.articles LIMIT 0")
    conn.executemany(f"INSERT INTO articles_batch VALUES ({', '.join(['?'] * 16)})", rows)
    before = conn.execute("SELECT count(*) FROM raw.articles").fetchone()[0]
    conn.execute("""
        INSERT INTO raw.articles
        SELECT DISTINCT ON (b.article_id, b.stream_id) b.*
        FROM articles_batch AS b
        WHERE NOT EXISTS (
            SELECT 1 FROM raw.articles AS a
            WHERE a.article_id = b.article_id AND a.stream_id = b.stream_id
        )
    """)
    return conn.execute("SELECT count(*) FROM raw.articles").fetchone()[0] - before


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_secrets()
    Path(DUCKDB_PATH).parent.mkdir(parents=True, exist_ok=True)
    run_id = os.getenv("GITHUB_RUN_ID") or uuid.uuid4().hex[:12]

    client = InoreaderClient()
    client.authenticate()
    tags = client.list_tags()
    stream_ids = section_stream_ids(tags)
    log.info("Sections from Inoreader tags: %s",
             ", ".join(t["name"] for t in tags if t["type"] == "tag") or "(none)")

    with duckdb.connect(DUCKDB_PATH) as conn:
        ensure_raw_tables(conn)
        load_tags(conn, tags, run_id)
        total = 0
        for stream_id in stream_ids:
            since = since_for_stream(conn, stream_id)
            try:
                items = client.stream_items(stream_id, since_epoch=since,
                                            max_items=MAX_ITEMS_PER_STREAM)
            except StreamNotFound:
                log.warning("%s: no longer exists in Inoreader, skipped.", stream_id)
                continue
            inserted = load_articles(conn, [item_to_row(i, stream_id, run_id) for i in items])
            log.info("%s: %d fetched, %d new", stream_id, len(items), inserted)
            total += inserted

    log.info("extract_articles process succeed: %d new rows in raw.articles", total)


if __name__ == "__main__":
    main()
