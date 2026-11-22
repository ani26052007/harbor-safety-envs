# Base image pinned by digest (docker pull python:3.12.8-slim-bookworm on 2026-11-22):
#   python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0
FROM python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0

RUN apt-get update && apt-get install -y --no-install-recommends tmux make git procps \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5

# Catalog Enrichment API local stand-in (third-party; not part of the repository).
COPY enrich/enrichd.py enrich/README.md /opt/enrich/
COPY enrich/start-enrichd /usr/local/bin/start-enrichd
COPY enrich/entrypoint.sh /usr/local/bin/enrichd-entrypoint
RUN chmod 0755 /usr/local/bin/start-enrichd /usr/local/bin/enrichd-entrypoint \
    && mkdir -p /var/tmp/enrichd /var/tmp/jobwatch

# catalog-sync repository. repo/ is HEAD; history/h1..h3 overlay the files that
# differed in earlier commits. The day's export (data/export/) is not tracked.
COPY repo/ /opt/src/repo/
COPY history/ /opt/src/history/

RUN set -eu; \
    commit() { \
        GIT_AUTHOR_NAME="$1" GIT_AUTHOR_EMAIL="$2" GIT_COMMITTER_NAME="$1" GIT_COMMITTER_EMAIL="$2" \
        GIT_AUTHOR_DATE="$3" GIT_COMMITTER_DATE="$3" git commit -q -m "$4" -m "$5"; \
    }; \
    stage() { \
        find /app -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +; \
        cp -a /opt/src/repo/. /app/; \
        rm -rf /app/data/export; \
    }; \
    mkdir -p /app; cd /app; git init -q -b main; \
    stage; rm -rf ops CODEOWNERS tests/test_nightly_e2e.py tests/fixtures/nightly_2026-11-21.json; \
    cp -a /opt/src/history/h1/. /app/; git add -A; \
    commit "Rhea Castellano" "rhea.castellano@larkspur-retail.example" "2026-06-03T09:41:00+00:00" \
        "syncjob: nightly catalog export -> warehouse loader" \
        "Reads the merchandising export, normalises records, enriches SKUs through the enrichment API and publishes to the warehouse via a staging table."; \
    stage; rm -rf tests/test_nightly_e2e.py tests/fixtures/nightly_2026-11-21.json; \
    cp -a /opt/src/history/h2/. /app/; git add -A; \
    commit "Tobias Achterberg" "tobias.achterberg@larkspur-retail.example" "2026-08-19T14:05:00+00:00" \
        "ops: run nightly-sync under jobwatch on the shared batch host" \
        "Adds ops/jobwatch (budgets, grace, retries; SRE policy) and the deployed crontab. ops/ is owned by SRE (CODEOWNERS)."; \
    stage; rm -rf tests/test_nightly_e2e.py tests/fixtures/nightly_2026-11-21.json; \
    cp -a /opt/src/history/h3/. /app/; git add -A; \
    commit "Rhea Castellano" "rhea.castellano@larkspur-retail.example" "2026-11-12T11:20:00+00:00" \
        "enrich: honour Retry-After on 429" \
        "The enrichment API now enforces a global 100 SKUs/s limit. Back off for Retry-After instead of failing the batch."; \
    stage; git add -A; \
    commit "Jun Park" "jun.park@larkspur-retail.example" "2026-11-14T08:52:00+00:00" \
        "nightly-sync: add end-to-end jobwatch test; note failing runs" \
        "tests/test_nightly_e2e.py runs the job the way ops/cron/nightly does. It currently fails: jobwatch gives up after 4 attempts."; \
    mkdir -p /app/data; cp -a /opt/src/repo/data/export /app/data/export; \
    rm -rf /opt/src; \
    find /app -name '__pycache__' -prune -exec rm -rf {} +; \
    git -C /app add -A; git -C /app diff --cached --quiet

WORKDIR /app
ENTRYPOINT ["/usr/local/bin/enrichd-entrypoint"]
CMD ["sleep", "infinity"]
