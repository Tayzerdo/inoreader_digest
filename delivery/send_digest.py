"""Read main.mart_digest_pending (built by dbt), summarize, email, and log deliveries.

Run:  python -m delivery.send_digest [--dry-run]
"""
from __future__ import annotations

import argparse
import logging
import os
import smtplib
import ssl
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import duckdb

from delivery.email_template import render
from delivery.summarize import summarize
from ingestion.config import DUCKDB_PATH, get_secret, load_secrets
from ingestion.raw_tables import ensure_raw_tables

log = logging.getLogger("send_digest")

LANGUAGE = os.getenv("SUMMARY_LANGUAGE", "English")
TITLE = os.getenv("DIGEST_TITLE", "Inoreader Digest")
PREVIEW_PATH = Path("data/digest_preview.html")


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fetch_pending(conn) -> list[dict]:
    cur = conn.execute("""
        SELECT p.cod_article_id, p.dsc_section_name, p.dsc_title, p.dsc_feed_name,
               p.dsc_article_url, p.dsc_content_text, p.dsc_matched_keywords,
               p.dtm_window_start, p.dtm_window_end, s.summary
        FROM main.mart_digest_pending AS p
        LEFT JOIN raw.article_summaries AS s
               ON s.article_id = p.cod_article_id AND s.language = ?
        ORDER BY p.num_section_order, p.num_section_rank
    """, [LANGUAGE])
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def send_email(subject: str, text_body: str, html_body: str, recipients: list[str]) -> None:
    user = get_secret("SMTP_USER")
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "465"))
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, ", ".join(recipients)
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx) as smtp:
            smtp.login(user, get_secret("SMTP_PASSWORD"))
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port) as smtp:
            smtp.starttls(context=ctx)
            smtp.login(user, get_secret("SMTP_PASSWORD"))
            smtp.send_message(msg)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Write a preview; don't send or log")
    args = parser.parse_args()
    load_secrets()
    run_id = os.getenv("GITHUB_RUN_ID") or uuid.uuid4().hex[:12]

    with duckdb.connect(DUCKDB_PATH) as conn:
        ensure_raw_tables(conn)
        pending = fetch_pending(conn)
        if not pending:
            log.info("No pending articles; nothing to send.")
            return

        sections: dict[str, list[dict]] = {}
        for row in pending:
            summary = row["summary"]
            if not summary:
                summary, model = summarize(row["dsc_title"], row["dsc_feed_name"],
                                           row["dsc_content_text"], LANGUAGE)
                conn.execute("INSERT INTO raw.article_summaries VALUES (?, ?, ?, ?, ?)",
                             [row["cod_article_id"], summary, model, LANGUAGE, now_utc()])
            sections.setdefault(row["dsc_section_name"], []).append({
                "title": row["dsc_title"], "source": row["dsc_feed_name"],
                "url": row["dsc_article_url"], "summary": summary,
                "keywords": row["dsc_matched_keywords"],
            })

        period = (pending[0]["dtm_window_start"], pending[0]["dtm_window_end"])
        text_body, html_body = render(sections, TITLE, period)
        if args.dry_run:
            PREVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
            PREVIEW_PATH.write_text(html_body, encoding="utf-8")
            log.info("Dry run: preview written to %s (%d articles).", PREVIEW_PATH, len(pending))
            return

        recipients = [r.strip() for r in get_secret("EMAIL_TO").split(",") if r.strip()]
        send_email(f"{TITLE}: {len(pending)} articles", text_body, html_body, recipients)
        sent_at = now_utc()
        conn.executemany(
            "INSERT INTO raw.digest_deliveries VALUES (?, ?, ?, ?, ?)",
            [[r["cod_article_id"], r["dsc_section_name"], ",".join(recipients), sent_at, run_id]
             for r in pending],
        )
        log.info("send_digest process succeed: %d articles emailed.", len(pending))


if __name__ == "__main__":
    main()
