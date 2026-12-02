# Inoreader Digest — dbt + DuckDB

## Project Overview

A pipeline that emails me a digest every **Monday, Wednesday and Friday**. Inoreader **rules** tag the articles I care about; **dbt** turns each rule's tag into an email section, removes duplicates and applies the send window; **Claude** summarizes each article; and the email links to every full article.

### Tech Stack

- **Python** — Inoreader API extraction (OAuth 2.0), summaries and email delivery
- **DuckDB** — local warehouse (`raw` schema + dbt models)
- **dbt** — filtering logic, modeling and data quality tests
- **GitHub Actions** — Mon/Wed/Fri orchestration, secrets management and CI
- **Tableau** — analysis of reading patterns (planned)

---

## Architecture

```text
Inoreader API (OAuth 2.0)
        |
        v
Python ingestion  ──▶  DuckDB raw.articles
                               |
                               v
               dbt staging → intermediate → marts
               (sections = Inoreader rule tags, read from the API)
                               |
                               v
                   mart_digest_pending
                               |
                               v
Python delivery: Claude summary → HTML email → raw.digest_deliveries
```

Every run is incremental: ingestion uses a per-stream watermark, and the delivery log guarantees an article is never emailed twice.

---

## Security: where the secrets live

Credentials are **never stored in the repository**.

| Where it runs | Where secrets come from |
| --- | --- |
| My machine | `../info/Inoreader/secrets.env`: an `info` folder next to the project, outside the repo, `chmod 600` |
| GitHub Actions | Encrypted repository secrets, injected as environment variables |

```text
workspace/
├── Inoreader/            ← this repo (public)
└── info/
    └── Inoreader/
        └── secrets.env   ← credentials (never in git)
```

If there is no `info` folder, the project falls back to `~/.config/inoreader_digest/secrets.env`, or to any path set in `INOREADER_DIGEST_SECRETS_FILE`.

- Fill in `secrets.env` by hand, or run `scripts/setup_secrets.py` for hidden prompts.
- `scripts/get_refresh_token.py` runs the OAuth login and saves the refresh token into that file. It never prints it.
- `scripts/push_github_secrets.sh` uploads the file's values to GitHub secrets with the `gh` CLI.
- `.gitignore` also blocks `.env`, `secrets*` and token files, as a second guard.
- The Inoreader app only requests the `read` scope.
- If Inoreader rotates the refresh token, it is saved back automatically (locally to the file; in CI to the GitHub secret when the optional `GH_SECRETS_PAT` is set).

---

## Data Modeling

### Sections come from Inoreader automatically

Inoreader is the single place to configure the digest:

1. A **rule** filters articles (keywords, feeds, whole words…).
2. The rule's action **Assign tag** labels the matches, ideally with the same name as the rule.
3. Every run reads the account's tags from the API (`raw.inoreader_tags`), and **each tag becomes an email section**, in Inoreader's tag order.

Creating, renaming or deleting a rule tag changes the email on the next run, with no code or seed edits. Folders are ignored; only tags count.

Optional: `seeds/digest_keywords.csv` can add extra `include` / `exclude` keywords per section (section name = tag name). It is empty by default.

### Models

| Layer | Model | Grain |
| --- | --- | --- |
| staging | `stg_inoreader_articles` | article × stream |
| staging | `stg_inoreader_tags` | folder or tag (tags = sections) |
| staging | `stg_inoreader_article_summaries`, `stg_inoreader_digest_deliveries`, `stg_seed_digest_keywords` | source rows, cleaned |
| intermediate | `int_article_sections` | article × section |
| intermediate | `int_article_keyword_matches` | article × section × matched keyword |
| intermediate | `int_article_selection` | article × section, with `is_selected` |
| marts | `fct_article_selection` | article × section, with delivery status |
| marts | `fct_digest_deliveries` | article × run |
| marts | `dim_feeds` | feed |
| marts | `mart_digest_pending` | article to send next |

**Selection rule:** an article is selected when it matches at least one `include` keyword (or the section has none) and no `exclude` keyword. Matching is case-insensitive and whole-word, so `ai` does not match `rain`.

**Send window:** each email covers everything that reached Inoreader **since the previous email** (with a 1-hour overlap; the delivery log prevents repeats). On the Mon/Wed/Fri schedule that is about 72 hours on Monday and 48 hours on Wednesday and Friday. The first email looks back `digest_first_run_lookback_hours` (72); missed runs are capped at `digest_max_lookback_hours` (168). The email header shows the exact window.

**Pending rule:** selected, never delivered, inside the send window, only in its highest-priority section, and at most `digest_max_articles_per_section` per section.

---

## Data Quality

- Unique and not-null keys on every staging and mart model.
- `dq_assert_pending_not_already_delivered`: an article is never emailed twice.
- `dq_assert_pending_has_no_excluded_keywords`: exclude rules always win.
- `dq_assert_pending_respects_section_limit`: the per-section cap holds.
- `dq_section_selection_rate`, `dq_feed_freshness`: monitoring views for tuning keywords and spotting dead feeds.
- Source freshness on `raw.articles` (warns after 26 hours).

---

## Setup

Requirements: Python 3.11+, an **Inoreader Pro** plan (needed for API access), and a Gmail **App Password** for sending.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Inoreader → Preferences → Developer: set the redirect URI to
#    http://localhost:8765/callback  (scope: read-only is enough)

# 2. Fill in ../info/Inoreader/secrets.env (App ID, App Key, email settings)

# 3. One-time OAuth login (saves the refresh token to the private file)
python scripts/get_refresh_token.py

# 4. In Inoreader, make each rule assign a tag: every tag becomes an email section

# 5. Run locally without sending
./run_pipeline.sh --dry-run      # open data/digest_preview.html
```

### Run on GitHub (Mon/Wed/Fri schedule)

```bash
git init && git add . && git commit -m "Inoreader digest: dbt + DuckDB"
gh repo create inoreader_digest --public --source=. --push
scripts/push_github_secrets.sh <your-user>/inoreader_digest
gh secret set GH_SECRETS_PAT --repo <your-user>/inoreader_digest   # paste the token when asked
```

`GH_SECRETS_PAT` is a fine-grained personal access token limited to this repository with **Secrets: read and write**. Inoreader rotates the refresh token on use; this lets the workflow save the new one back to the `INOREADER_REFRESH_TOKEN` secret. Without it, the stored token can go stale after a run.

Then: **Actions → Inoreader digest (Mon/Wed/Fri) → Run workflow** with *dry_run* ticked, and download the `digest-preview` artifact. After that it runs every Monday, Wednesday and Friday at 07:17 Lisbon time all year (the schedule uses `timezone: "Europe/Lisbon"`, so daylight saving is handled automatically).

Optional repository variables: `SUMMARY_LANGUAGE` (e.g. `Portuguese`), `SMTP_HOST`, `SMTP_PORT`.

**One refresh token, one place.** GitHub and a local run share the same Inoreader refresh token, and each rotation can invalidate the other copy. Once GitHub is live, avoid running locally. If you do, run `scripts/push_github_secrets.sh` afterwards to re-sync, or `scripts/get_refresh_token.py` if the local token has gone stale.

The DuckDB file persists between runs through the GitHub Actions cache, so no article data is committed. The cache expires after 7 days without a run, but the Mon/Wed/Fri schedule keeps it alive. If it does expire, the next run starts again from the last 72 hours. GitHub emails you if a scheduled run fails.

---

## Project Structure

```text
inoreader_digest/
├── .github/workflows/digest.yml
├── data/                 # local DuckDB + preview (git-ignored)
├── delivery/             # summaries + email
├── ingestion/            # Inoreader API → raw schema
├── macros/
├── models/
│   ├── staging/
│   ├── intermediate/
│   ├── marts/
│   └── data_quality/
├── python_tests/
├── scripts/              # secrets setup, OAuth login, GitHub secrets upload
├── seeds/                # optional extra keyword rules
├── tests/                # dbt singular tests
├── dbt_project.yml
├── profiles.yml          # DuckDB path only, no credentials
└── run_pipeline.sh
```

---

## Project Roadmap

### Backlog

- Tableau dashboard on `fct_article_selection` (articles per feed, keyword hit rates, delivery history).
- LLM-based relevance scoring as a second filter after the keyword rules.
- Snapshot of keyword rule changes to track how filtering evolves.
