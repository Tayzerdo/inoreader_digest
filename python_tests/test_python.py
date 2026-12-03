import os
import stat
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# duckdb is only needed at runtime; stub it so these unit tests run anywhere.
sys.modules.setdefault("duckdb", types.SimpleNamespace(DuckDBPyConnection=object))

from delivery.email_template import render  # noqa: E402
from delivery.summarize import excerpt  # noqa: E402
from ingestion import config  # noqa: E402
from ingestion.extract_articles import section_stream_ids  # noqa: E402
from ingestion.inoreader_client import InoreaderClient, item_to_row  # noqa: E402


def test_save_and_load_secret_file(tmp_path, monkeypatch):
    path = tmp_path / "sub" / "secrets.env"
    monkeypatch.delenv("INOREADER_APP_ID", raising=False)
    config.save_secret("INOREADER_APP_ID", "abc", path)
    config.save_secret("INOREADER_APP_ID", "xyz", path)  # update, not duplicate
    assert path.read_text().count("INOREADER_APP_ID=") == 1
    assert stat.S_IMODE(path.stat().st_mode) == 0o600

    monkeypatch.delenv("INOREADER_APP_ID", raising=False)
    config.load_secrets(path)
    assert os.environ["INOREADER_APP_ID"] == "xyz"


def test_env_vars_win_over_file(tmp_path, monkeypatch):
    path = tmp_path / "secrets.env"
    path.write_text("SMTP_USER=file@x.com\n")
    monkeypatch.setenv("SMTP_USER", "env@x.com")
    config.load_secrets(path)
    assert os.environ["SMTP_USER"] == "env@x.com"


def test_rotated_token_saved_locally(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("INOREADER_DIGEST_SECRETS_FILE", str(tmp_path / "s.env"))
    config.persist_rotated_refresh_token("new-token")
    assert "INOREADER_REFRESH_TOKEN=new-token" in (tmp_path / "s.env").read_text()


def test_secrets_file_location_order(tmp_path, monkeypatch):
    monkeypatch.setenv("INOREADER_DIGEST_SECRETS_FILE", str(tmp_path / "x.env"))
    assert config.secrets_file() == tmp_path / "x.env"
    monkeypatch.delenv("INOREADER_DIGEST_SECRETS_FILE")
    info = tmp_path / "info" / "Inoreader"
    monkeypatch.setattr(config, "SIBLING_SECRETS_FILE", info / "secrets.env")
    assert config.secrets_file() == config.HOME_SECRETS_FILE   # no info folder yet
    info.mkdir(parents=True)
    assert config.secrets_file() == info / "secrets.env"


def test_failed_secret_update_does_not_crash(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GH_SECRETS_PAT", "x")
    monkeypatch.setenv("GITHUB_REPOSITORY", "me/repo")
    fake = types.SimpleNamespace(returncode=1, stderr="HTTP 403: Resource not accessible")
    monkeypatch.setattr(config.subprocess, "run", lambda *a, **k: fake)
    config.persist_rotated_refresh_token("new")  # must not raise
    assert "::error::" in capsys.readouterr().out


def test_item_to_row_matches_raw_columns():
    item = {"id": "tag:1", "title": "T", "canonical": [{"href": "https://u"}],
            "origin": {"streamId": "feed/x", "title": "Feed", "htmlUrl": "https://f"},
            "published": 1700000000, "crawlTimeMsec": "1700000000123",
            "summary": {"content": "<p>c</p>"}}
    row = item_to_row(item, "user/-/label/Data", "run1")
    assert len(row) == 16
    assert row[0:4] == ("tag:1", "user/-/label/Data", "T", "https://u")
    assert row[6] == "Feed" and row[10] == 1700000000123


def test_list_tags_parses_api_and_hides_user_id(monkeypatch):
    monkeypatch.setenv("INOREADER_APP_ID", "x")
    monkeypatch.setenv("INOREADER_APP_KEY", "x")
    monkeypatch.setenv("INOREADER_REFRESH_TOKEN", "x")
    client = InoreaderClient()
    monkeypatch.setattr(client, "_get", lambda url, params: {"tags": [
        {"id": "user/1000000001/state/com.google/starred"},
        {"id": "user/1000000001/label/Solar", "type": "folder"},
        {"id": "user/1000000001/label/Data & Analytics", "type": "tag"},
        {"id": "user/1000000001/label/EV & Mobility", "type": "tag"},
    ]})
    tags = client.list_tags()
    assert [t["name"] for t in tags] == ["Solar", "Data & Analytics", "EV & Mobility"]
    assert tags[1]["stream_id"] == "user/-/label/Data & Analytics"
    assert [t["position"] for t in tags] == [1, 2, 3]
    assert section_stream_ids(tags) == ["user/-/label/Data & Analytics", "user/-/label/EV & Mobility"]


def test_render_escapes_and_links():
    text, html = render({"S": [{"title": "<b>x</b>", "source": "F", "url": "https://a",
                               "summary": "a & b", "keywords": "dbt"}]}, "Digest")
    assert "&lt;b&gt;" in html and "a &amp; b" in html and "Read full article" in html
    assert "https://a" in text and "matched: dbt" in text


def test_render_shows_send_window():
    from datetime import datetime
    text, html = render({"S": []}, "Digest",
                        (datetime(2026, 11, 27, 7, 17), datetime(2026, 11, 30, 7, 17)))
    assert "Fri 27 Nov 07:17 → Mon 30 Nov 2026 07:17 UTC" in text
    assert "→" in html


def test_excerpt():
    assert excerpt("short") == "short"
    assert excerpt("word " * 200).endswith("…")
