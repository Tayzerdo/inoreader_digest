"""Inoreader API client (OAuth 2.0). Docs: https://www.inoreader.com/developers/"""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote

import requests

from ingestion.config import get_secret, persist_rotated_refresh_token

log = logging.getLogger(__name__)

BASE_URL = "https://www.inoreader.com"
TOKEN_URL = f"{BASE_URL}/oauth2/token"
PAGE_SIZE = 100  # API maximum


class StreamNotFound(Exception):
    """The stream id (folder, tag or feed) doesn't exist in this account."""


def normalize_stream_id(stream_id: str) -> str:
    """user/1000000001/label/X -> user/-/label/X ('-' = logged-in user; keeps the id out of git)."""
    return re.sub(r"^user/\d+/", "user/-/", stream_id or "")


class RateLimited(Exception):
    """Inoreader's daily request quota is used up; try again after the reset."""


class InoreaderClient:
    def __init__(self, timeout: int = 30):
        self.app_id = get_secret("INOREADER_APP_ID")
        self.app_key = get_secret("INOREADER_APP_KEY")
        self.refresh_token = get_secret("INOREADER_REFRESH_TOKEN")
        self.timeout = timeout
        self.session = requests.Session()
        self._expires_at = 0.0

    def authenticate(self) -> None:
        """Exchange the refresh token for a short-lived access token."""
        resp = requests.post(
            TOKEN_URL,
            data={
                "client_id": self.app_id,
                "client_secret": self.app_key,
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=self.timeout,
        )
        if resp.status_code in (400, 401):
            raise SystemExit(
                "Inoreader rejected the refresh token. Run scripts/get_refresh_token.py again."
            )
        resp.raise_for_status()
        payload = resp.json()
        self.session.headers["Authorization"] = f"Bearer {payload['access_token']}"
        self._expires_at = time.time() + int(payload.get("expires_in", 3600)) - 60

        new_refresh = payload.get("refresh_token")
        if new_refresh and new_refresh != self.refresh_token:
            self.refresh_token = new_refresh
            persist_rotated_refresh_token(new_refresh)

    def _get(self, url: str, params: dict) -> dict:
        if time.time() >= self._expires_at:
            self.authenticate()
        resp = self.session.get(url, params=params, timeout=self.timeout)
        used, limit = resp.headers.get("X-Reader-Zone1-Usage"), resp.headers.get("X-Reader-Zone1-Limit")
        if used and limit:
            log.info("Inoreader read quota used today: %s/%s", used, limit)
        if resp.status_code == 403:
            raise SystemExit("Inoreader returned 403: the API needs a Pro plan, or the app lacks access.")
        if resp.status_code == 429:
            raise SystemExit("Inoreader daily rate limit reached. Try again after the reset.")
        if resp.status_code in (400, 404) and "/stream/contents/" in url:
            raise StreamNotFound(resp.text.strip()[:200])
        resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, params: list[tuple[str, str]]) -> None:
        """Write call (zone 2). `params` is a list of pairs so keys like 'a' can repeat."""
        if time.time() >= self._expires_at:
            self.authenticate()
        resp = self.session.post(f"{BASE_URL}/reader/api/0/{path}", data=params, timeout=self.timeout)
        used, limit = resp.headers.get("X-Reader-Zone2-Usage"), resp.headers.get("X-Reader-Zone2-Limit")
        if used and limit:
            log.info("Inoreader write quota used today: %s/%s", used, limit)
        if resp.status_code == 429:
            raise RateLimited("Inoreader daily write limit reached")
        if resp.status_code in (401, 403):
            raise SystemExit(
                f"Inoreader refused the write ({resp.status_code}). The refresh token needs the "
                "'write' scope: run python scripts/get_refresh_token.py again."
            )
        resp.raise_for_status()

    def subscriptions(self) -> list[dict]:
        """Raw subscription list: id, title, categories (folders), url, htmlUrl, ..."""
        return self._get(f"{BASE_URL}/reader/api/0/subscription/list", {}).get("subscriptions", [])

    def edit_subscription(self, action: str, feed_id: str, title: str | None = None,
                          add_folders: list[str] = (), remove_folders: list[str] = ()) -> None:
        """action: 'subscribe', 'edit' or 'unsubscribe'. Folders are plain names."""
        params = [("ac", action), ("s", feed_id)]
        if title:
            params.append(("t", title))
        params += [("a", f"user/-/label/{f}") for f in add_folders]
        params += [("r", f"user/-/label/{f}") for f in remove_folders]
        self._post("subscription/edit", params)

    def list_tags(self) -> list[dict]:
        """Folders and tags in the account, in Inoreader's order (1 API request)."""
        data = self._get(f"{BASE_URL}/reader/api/0/tag/list", {"types": 1})
        out: list[dict] = []
        for t in data.get("tags", []):
            sid = t.get("id", "")
            if "/label/" not in sid:
                continue  # system states like starred/read
            out.append({
                "stream_id": normalize_stream_id(sid),
                "name": sid.split("/label/", 1)[1],
                "type": t.get("type") or "tag",
                "position": len(out) + 1,
            })
        return out

    def list_streams(self) -> list[tuple[str, str]]:
        """(stream_id, kind) for every folder, tag and subscribed feed in the account."""
        out = [(t["stream_id"], t["type"]) for t in self.list_tags()]
        for s in self.subscriptions():
            out.append((s.get("id", ""), f"feed: {s.get('title', '')}"))
        return out

    def stream_items(self, stream_id: str, since_epoch: int, max_items: int = 500) -> list[dict]:
        """All items in a stream (feed, folder or tag) newer than `since_epoch`."""
        url = f"{BASE_URL}/reader/api/0/stream/contents/{quote(stream_id, safe='')}"
        params: dict = {"n": PAGE_SIZE, "ot": since_epoch}
        items: list[dict] = []
        while len(items) < max_items:
            data = self._get(url, params)
            items.extend(data.get("items", []))
            if not data.get("continuation"):
                break
            params["c"] = data["continuation"]
        return items[:max_items]


def item_to_row(item: dict, stream_id: str, run_id: str) -> tuple:
    """Flatten one API item into the raw.articles column order."""
    links = item.get("canonical") or item.get("alternate") or [{}]
    origin = item.get("origin") or {}
    return (
        item.get("id"),
        stream_id,
        item.get("title"),
        links[0].get("href"),
        item.get("author"),
        origin.get("streamId"),
        origin.get("title"),
        origin.get("htmlUrl"),
        int(item.get("published") or 0) or None,
        int(item.get("updated") or 0) or None,
        int(item.get("crawlTimeMsec") or 0) or None,
        (item.get("summary") or {}).get("content"),
        json.dumps(item.get("categories") or []),
        json.dumps(item, ensure_ascii=False),
        datetime.now(timezone.utc).replace(tzinfo=None),
        run_id,
    )
