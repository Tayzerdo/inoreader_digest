"""Apply the dsc_action column of seeds/feed_list.csv to Inoreader.

dsc_action
  add      subscribe to dsc_feed_url, with dsc_feed_title, in dsc_folders
  modify   make Inoreader's title and folders match the row
  remove   unsubscribe, and delete the row from the CSV
  (blank)  nothing to do

dsc_folders may hold several folders separated by ';'. A folder that doesn't exist
yet is created by Inoreader. 'add' on a feed you already follow is treated as
'modify', and 'modify' on one you don't follow as 'add'.

The CSV is saved after every successful call (action cleared, or row deleted), so if
the daily write limit stops a run, running it again later carries on where it stopped.
When everything is done the CSV is refreshed from Inoreader (python -m ingestion.feed_list).

Needs a refresh token with the 'write' scope (python scripts/get_refresh_token.py).

Run:  python -m ingestion.feed_sync            # dry run: prints the plan, changes nothing
      python -m ingestion.feed_sync --apply    # do it
"""
from __future__ import annotations

import argparse
import html
import logging
import time
from pathlib import Path

from ingestion.config import load_secrets
from ingestion.feed_list import FEED_LIST_PATH, folder_names, read_csv, refresh, write_csv
from ingestion.inoreader_client import InoreaderClient, RateLimited

log = logging.getLogger("feed_sync")

ACTIONS = ("remove", "modify", "add")  # also the run order: cleanup before growth


def split_folders(value: str | None) -> list[str]:
    return [f.strip() for f in (value or "").split(";") if f.strip()]


def feed_id(row: dict) -> str:
    return (row.get("dsc_feed_id") or "").strip() or "feed/" + (row.get("dsc_feed_url") or "").strip()


def title(row: dict) -> str:
    return html.unescape(row.get("dsc_feed_title") or "").strip()


def plan(rows: list[dict], live: dict[str, dict]) -> list[dict]:
    """One step per row with an action: what to call, and with which arguments."""
    steps = []
    for row in rows:
        action = (row.get("dsc_action") or "").strip().lower()
        if not action:
            continue
        if action not in ACTIONS:
            raise SystemExit(f"Unknown dsc_action {action!r} on {row.get('dsc_feed_title')!r}. "
                             f"Use one of: {', '.join(ACTIONS)}.")
        if action == "add" and not (row.get("dsc_feed_url") or row.get("dsc_feed_id")):
            raise SystemExit(f"{row.get('dsc_feed_title')!r} is marked 'add' but has no dsc_feed_url.")
        fid, want = feed_id(row), split_folders(row.get("dsc_folders"))
        have = live.get(fid)
        step = {"row": row, "feed_id": fid, "action": action, "title": None,
                "add_folders": [], "remove_folders": []}
        if action == "remove":
            if have is None:
                step["action"] = "drop"  # already gone from Inoreader: just tidy the CSV
        elif have is None:
            step.update(action="subscribe", title=title(row), add_folders=want)
        else:
            step["action"] = "edit"
            if title(row) and title(row) != have["title"]:
                step["title"] = title(row)
            step["add_folders"] = [f for f in want if f not in have["folders"]]
            step["remove_folders"] = [f for f in have["folders"] if f not in want]
            if not (step["title"] or step["add_folders"] or step["remove_folders"]):
                step["action"] = "noop"  # already matches: just clear the action
        steps.append(step)
    return sorted(steps, key=lambda s: ACTIONS.index(s["row"]["dsc_action"].strip().lower()))


def describe(step: dict) -> str:
    name = (step["row"].get("dsc_feed_title") or step["feed_id"])[:55]
    parts = []
    if step["title"] and step["action"] == "edit":
        parts.append(f"rename → {step['title']!r}")
    parts += [f"+{f}" for f in step["add_folders"]] + [f"-{f}" for f in step["remove_folders"]]
    return f"  {step['action']:<11} {name:<57} {' '.join(parts)}"


def apply(client: InoreaderClient, steps: list[dict], rows: list[dict], path: Path) -> int:
    done = 0
    for step in steps:
        row, action = step["row"], step["action"]
        if action == "remove":
            client.edit_subscription("unsubscribe", step["feed_id"])
        elif action in ("subscribe", "edit"):
            client.edit_subscription(action, step["feed_id"], title=step["title"],
                                     add_folders=step["add_folders"],
                                     remove_folders=step["remove_folders"])
        if action in ("remove", "drop"):
            rows.remove(row)
        else:
            row["dsc_action"] = ""
        write_csv(rows, path)  # save progress after every call: safe to stop and resume
        done += 1
        if action not in ("drop", "noop"):
            time.sleep(0.3)
    return done


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="make the changes (default: dry run)")
    ap.add_argument("--csv", type=Path, default=FEED_LIST_PATH)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    rows = read_csv(args.csv)
    if not any((r.get("dsc_action") or "").strip() for r in rows):
        log.info("No dsc_action set in %s: nothing to do.", args.csv)
        return

    load_secrets()
    client = InoreaderClient()
    client.authenticate()
    live = {s["id"]: {"title": s.get("title", ""), "folders": folder_names(s)}
            for s in client.subscriptions()}
    steps = plan(rows, live)

    calls = sum(1 for s in steps if s["action"] not in ("drop", "noop"))
    print(f"\nPlan for {args.csv.name}: {len(steps)} row(s), {calls} Inoreader write call(s)")
    for step in steps:
        print(describe(step))
    if not args.apply:
        print("\nDry run: nothing changed. Re-run with --apply to do it.")
        return

    try:
        done = apply(client, steps, rows, args.csv)
    except RateLimited as exc:
        log.warning("%s. Progress is saved in the CSV: run again after the reset to continue.", exc)
        return
    log.info("feed_sync process succeed: %d/%d rows applied", done, len(steps))
    refresh(client, args.csv)
    log.info("Refreshed %s from Inoreader.", args.csv)


if __name__ == "__main__":
    main()
