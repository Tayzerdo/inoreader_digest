"""Secrets and settings.

Secrets NEVER live inside the repository. They are read, in this order, from:
  1. Real environment variables (this is how GitHub Actions secrets arrive)
  2. A private file OUTSIDE the repo. The first location that exists wins:
       a. $INOREADER_DIGEST_SECRETS_FILE, if set
       b. ../info/Inoreader/secrets.env   (an "info" folder next to this project)
       c. ~/.config/inoreader_digest/secrets.env

Fill in the file by hand, or run:  python scripts/setup_secrets.py
"""
from __future__ import annotations

import logging
import os
import stat
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SIBLING_SECRETS_FILE = PROJECT_ROOT.parent / "info" / "Inoreader" / "secrets.env"
HOME_SECRETS_FILE = Path.home() / ".config" / "inoreader_digest" / "secrets.env"
DUCKDB_PATH = os.getenv("DUCKDB_PATH", "data/inoreader_digest.duckdb")

SECRET_KEYS = [
    "INOREADER_APP_ID",
    "INOREADER_APP_KEY",
    "INOREADER_REFRESH_TOKEN",
    "ANTHROPIC_API_KEY",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "EMAIL_TO",
]


def secrets_file() -> Path:
    explicit = os.getenv("INOREADER_DIGEST_SECRETS_FILE")
    if explicit:
        return Path(explicit).expanduser()
    if SIBLING_SECRETS_FILE.parent.exists():
        return SIBLING_SECRETS_FILE
    return HOME_SECRETS_FILE


def _parse(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_secrets(path: Path | None = None) -> None:
    """Load the private secrets file into os.environ without overriding real env vars."""
    path = path or secrets_file()
    if not path.exists():
        log.info("No secrets file at %s; using environment variables only.", path)
        return
    if os.name == "posix" and path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        log.warning("%s is readable by other users. Fix with: chmod 600 %s", path, path)
    for key, value in _parse(path).items():
        if value:
            os.environ.setdefault(key, value)


def get_secret(name: str, required: bool = True, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise SystemExit(
            f"Missing {name}. Add it to {secrets_file()} (python scripts/setup_secrets.py) "
            "or, in GitHub, to Settings → Secrets and variables → Actions."
        )
    return value or ""


def save_secret(name: str, value: str, path: Path | None = None) -> Path:
    """Create or update one KEY=VALUE line in the private secrets file (chmod 600)."""
    path = path or secrets_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.parent.chmod(0o700)
    except OSError:
        pass
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    replaced = False
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == name:
            lines[i] = f"{name}={value}"
            replaced = True
    if not replaced:
        lines.append(f"{name}={value}")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    path.chmod(0o600)
    os.environ[name] = value
    return path


def persist_rotated_refresh_token(token: str) -> None:
    """Keep the newest refresh token wherever this run gets its secrets from."""
    if os.getenv("GITHUB_ACTIONS") == "true":
        pat = os.getenv("GH_SECRETS_PAT")
        repo = os.getenv("GITHUB_REPOSITORY")
        if not (pat and repo):
            log.error(
                "Inoreader rotated the refresh token, but GH_SECRETS_PAT is not set, so the "
                "INOREADER_REFRESH_TOKEN secret can't be updated automatically. "
                "Re-run scripts/get_refresh_token.py locally and re-upload the secret."
            )
            return
        # Token goes through stdin, never the command line or logs.
        result = subprocess.run(
            ["gh", "secret", "set", "INOREADER_REFRESH_TOKEN", "--repo", repo],
            input=token, text=True, env={**os.environ, "GH_TOKEN": pat},
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        if result.returncode == 0:
            log.info("Updated the INOREADER_REFRESH_TOKEN GitHub secret.")
            return
        # Don't kill the digest: this run already has a valid access token.
        # "::error::" shows as a red annotation on the GitHub run page.
        print(
            "::error::Could not save the rotated Inoreader refresh token "
            f"({result.stderr.strip()[:200]}). Give GH_SECRETS_PAT 'Secrets: Read and write' "
            "on this repo, then run scripts/get_refresh_token.py and "
            "scripts/push_github_secrets.sh locally.",
            flush=True,
        )
    else:
        path = save_secret("INOREADER_REFRESH_TOKEN", token)
        log.info("Saved the rotated refresh token to %s", path)
