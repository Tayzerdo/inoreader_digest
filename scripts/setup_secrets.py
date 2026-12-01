"""Create/update your private secrets file OUTSIDE the repo (default
~/.config/inoreader_digest/secrets.env, chmod 600). Values are typed hidden and never echoed.

Run:  python scripts/setup_secrets.py
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.config import SECRET_KEYS, _parse, save_secret, secrets_file  # noqa: E402

HELP = {
    "INOREADER_APP_ID": "Inoreader → Preferences → Developer → App ID",
    "INOREADER_APP_KEY": "Inoreader → Preferences → Developer → App Key",
    "INOREADER_REFRESH_TOKEN": "leave blank: scripts/get_refresh_token.py fills it in",
    "ANTHROPIC_API_KEY": "optional, for Claude summaries (console.anthropic.com)",
    "SMTP_USER": "the Gmail address that sends the digest",
    "SMTP_PASSWORD": "Gmail App Password (myaccount.google.com/apppasswords), not your normal password",
    "EMAIL_TO": "recipient(s), comma-separated",
}
VISIBLE = {"SMTP_USER", "EMAIL_TO"}

path = secrets_file()
current = _parse(path) if path.exists() else {}
print(f"Secrets file: {path}\nPress Enter to keep the current value.\n")

for key in SECRET_KEYS:
    status = "set" if current.get(key) else "not set"
    prompt = f"{key} [{status}] ({HELP[key]}): "
    value = (input(prompt) if key in VISIBLE else getpass.getpass(prompt)).strip()
    if value:
        save_secret(key, value, path)
    elif key not in current:
        save_secret(key, "", path)

print(f"\nSaved to {path} with permissions 600. It is outside the repo, so git never sees it.")
