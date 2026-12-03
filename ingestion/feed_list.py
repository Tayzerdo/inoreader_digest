"""Refresh seeds/feed_list.csv from Inoreader: the single file for managing your feeds.

Every subscribed feed gets one row with its live folders, URLs and stats. Your own
columns (dsc_verification_status, dsc_notes) are kept. Rows with a pending
dsc_action are left exactly as you wrote them, so nothing you queued for
ingestion.feed_sync is lost. Uses 2 API requests.

Run:  python -m ingestion.feed_list
"""
from __future__ import annotations

import csv
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ingestion.config import PROJECT_ROOT, load_secrets
from ingestion.inoreader_client import BASE_URL, InoreaderClient

log = logging.getLogger("feed_list")

FEED_LIST_PATH = PROJECT_ROOT / "seeds" / "feed_list.csv"
LIVE_COLUMNS = [  # refreshed from Inoreader on every export
    "dsc_feed_title",
    "dsc_folders",
    "dsc_feed_url",
    "dsc_site_url",
    "dsc_feed_id",
    "dat_first_item_utc",
    "dat_newest_item_utc",
    "qty_unread",
]
STATS_COLUMNS = ["dat_first_item_utc", "dat_newest_item_utc", "qty_unread"]
USER_COLUMNS = ["dsc_verification_status", "dsc_notes", "dsc_action"]  # never overwritten
COLUMNS = LIVE_COLUMNS + USER_COLUMNS


def _utc(value) -> str:
    """Epoch in s, ms or µs -> 'YYYY-MM-DD HH:MM:SS' UTC, or ''.

    The unit is guessed from the size: Inoreader's 'firstitemmsec' is really µs.
    """
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return ""
    if seconds <= 0:
        return ""
    while seconds > 1e11:  # more than ~5000 years in seconds → it's ms or µs
        seconds /= 1000
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def folder_names(subscription: dict) -> list[str]:
    return [c.get("label") or c.get("id", "").split("/label/")[-1]
            for c in subscription.get("categories") or [] if "/label/" in c.get("id", "")]


def live_rows(subscriptions: list[dict], unread: list[dict]) -> list[dict]:
    """One row per subscription, straight from the API."""
    unread_by_id = {u.get("id"): u for u in unread}
    rows = []
    for s in subscriptions:
        counts = unread_by_id.get(s.get("id"), {})
        rows.append({
            "dsc_feed_title": s.get("title", ""),
            "dsc_folders": "; ".join(folder_names(s)),
            "dsc_feed_url": s.get("url", ""),
            "dsc_site_url": s.get("htmlUrl", ""),
            "dsc_feed_id": s.get("id", ""),
            "dat_first_item_utc": _utc(s.get("firstitemmsec")),
            "dat_newest_item_utc": _utc(counts.get("newestItemTimestampUsec")),
            "qty_unread": counts.get("count", ""),
        })
    return rows


def merge(live: list[dict], existing: list[dict]) -> list[dict]:
    """Live feeds + what the CSV already knows.

    - live feed with a pending action in the CSV: keep the CSV row, refresh only the stats
    - live feed without one: live values, plus the CSV's notes/status
    - CSV row not in Inoreader: kept only while its action is 'add' (not uploaded yet)
    Rows are matched on feed id, then feed URL, then title: Inoreader may store a feed
    under a different URL than the one subscribed to (redirects, http -> https).
    """
    by_id = {r.get("dsc_feed_id"): r for r in existing if r.get("dsc_feed_id")}
    by_url = {r.get("dsc_feed_url"): r for r in existing if r.get("dsc_feed_url")}
    by_title = {r.get("dsc_feed_title", "").strip().casefold(): r
                for r in existing if r.get("dsc_feed_title")}
    used: set[int] = set()
    out = []
    for row in live:
        old = (by_id.get(row["dsc_feed_id"]) or by_url.get(row["dsc_feed_url"])
               or by_title.get(row["dsc_feed_title"].strip().casefold()))
        if old is None or id(old) in used:
            out.append({**{c: "" for c in USER_COLUMNS}, **row})
            continue
        used.add(id(old))
        if (old.get("dsc_action") or "").strip():
            out.append({**old, **{c: row[c] for c in STATS_COLUMNS}})
        else:
            out.append({**row, **{c: old.get(c, "") for c in USER_COLUMNS}})
    for old in existing:
        if id(old) not in used and (old.get("dsc_action") or "").strip().lower() == "add":
            out.append(old)
    return sorted(out, key=lambda r: ((r.get("dsc_folders") or "").casefold(),
                                      (r.get("dsc_feed_title") or "").casefold()))


def read_csv(path: Path = FEED_LIST_PATH) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(rows: list[dict], path: Path = FEED_LIST_PATH) -> None:
    """Atomic write, so a crash mid-sync never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({c: r.get(c, "") for c in COLUMNS} for r in rows)
    os.replace(tmp, path)


def refresh(client: InoreaderClient, path: Path = FEED_LIST_PATH) -> list[dict]:
    subs = client.subscriptions()
    unread = client._get(f"{BASE_URL}/reader/api/0/unread-count", {}).get("unreadcounts", [])
    rows = merge(live_rows(subs, unread), read_csv(path))
    write_csv(rows, path)
    return rows


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_secrets()
    client = InoreaderClient()
    client.authenticate()
    rows = refresh(client)
    pending = sum(1 for r in rows if (r.get("dsc_action") or "").strip())
    log.info("feed_list process succeed: %d rows in %s (%d with a pending action)",
             len(rows), FEED_LIST_PATH, pending)


if __name__ == "__main__":
    main()
