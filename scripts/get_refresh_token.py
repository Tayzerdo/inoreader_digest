"""One-time OAuth 2.0 login (https://www.inoreader.com/developers/oauth).

Reads INOREADER_APP_ID / INOREADER_APP_KEY from your private secrets file, opens the
Inoreader consent page, catches the redirect locally, and saves the refresh token back
into the same file. The token is never printed.

The redirect URI in your Inoreader app settings must match INOREADER_REDIRECT_URI
(default http://localhost:8765/callback).

Run:  python scripts/get_refresh_token.py
"""
import http.server
import os
import secrets
import sys
import urllib.parse
import webbrowser
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ingestion.config import get_secret, load_secrets, save_secret  # noqa: E402

load_secrets()
APP_ID = get_secret("INOREADER_APP_ID")
APP_KEY = get_secret("INOREADER_APP_KEY")
REDIRECT_URI = os.getenv("INOREADER_REDIRECT_URI", "http://localhost:8765/callback")
redirect = urllib.parse.urlparse(REDIRECT_URI)
STATE = secrets.token_urlsafe(24)
result: dict = {}


class CallbackHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        ok = qs.get("state", [""])[0] == STATE and "code" in qs
        if ok:
            result["code"] = qs["code"][0]
        self.send_response(200 if ok else 400)
        self.end_headers()
        self.wfile.write(b"Authorized. You can close this tab." if ok else b"Invalid state or missing code.")

    def log_message(self, *args):
        pass


auth_url = "https://www.inoreader.com/oauth2/auth?" + urllib.parse.urlencode({
    "client_id": APP_ID, "redirect_uri": REDIRECT_URI,
    "response_type": "code", "scope": "read write", "state": STATE,  # write: feed sync
})
print("Opening Inoreader to authorize this app…")
webbrowser.open(auth_url)
server = http.server.HTTPServer((redirect.hostname, redirect.port or 80), CallbackHandler)
while "code" not in result:
    server.handle_request()

resp = requests.post(
    "https://www.inoreader.com/oauth2/token",
    data={"code": result["code"], "redirect_uri": REDIRECT_URI, "client_id": APP_ID,
          "client_secret": APP_KEY, "scope": "", "grant_type": "authorization_code"},
    headers={"Content-Type": "application/x-www-form-urlencoded"},
    timeout=30,
)
resp.raise_for_status()
path = save_secret("INOREADER_REFRESH_TOKEN", resp.json()["refresh_token"])
print(f"Refresh token saved to {path}. Next: ./run_pipeline.sh --dry-run")
