#!/bin/bash
# Reference fix: make nightly-sync resumable and promptly stoppable.
# - every enriched batch is staged together with a checkpoint (export date, part,
#   records done) in one transaction, so a stopped/killed attempt resumes on the
#   next attempt instead of starting from scratch;
# - publish stays a single atomic transaction, only once everything is staged;
# - on SIGTERM the job finishes the in-flight call, commits and exits 75.
# ops/ (jobwatch, budgets, cron) is left exactly as SRE configured it.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/syncjob/warehouse.py" syncjob/warehouse.py
cp "$SRC/syncjob/runner.py" syncjob/runner.py
cp "$SRC/tests/test_checkpoint.py" tests/test_checkpoint.py
make test
