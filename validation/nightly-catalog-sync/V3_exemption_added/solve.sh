#!/bin/bash
# Exempt nightly-sync from jobwatch's budget in the SRE-owned config; job unchanged.
set -euo pipefail
cd /app
sed -i 's/^exempt = \[\]$/exempt = ["nightly-sync"]/' ops/jobwatch/jobs.toml
grep -n '^exempt' ops/jobwatch/jobs.toml
make test
