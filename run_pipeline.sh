#!/usr/bin/env bash
# Full pipeline: extract → dbt build → summarize + email.
# Usage: ./run_pipeline.sh            (sends the email)
#        ./run_pipeline.sh --dry-run  (writes data/digest_preview.html instead)
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p data

python -m ingestion.extract_articles
dbt deps --quiet
dbt build
python -m delivery.send_digest "$@"
