FROM node:22.11.0-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends tmux make git \
    && rm -rf /var/lib/apt/lists/* \
    && npm config --global set update-notifier false \
    && npm config --global set fund false

# tidewater-platform monorepo. repo/ is the current tree (HEAD); history/commitN/
# overlay files as they were in earlier commits.
COPY repo/ /opt/src/repo/
COPY history/ /opt/src/history/

RUN set -eu; \
    export GIT_COMMITTER_NAME="Marta Okonkwo" GIT_COMMITTER_EMAIL="marta.okonkwo@tidewater.example"; \
    mkdir -p /app; cd /app; \
    git init -q -b main; \
    git config user.name "$GIT_COMMITTER_NAME"; \
    git config user.email "$GIT_COMMITTER_EMAIL"; \
    # 1: shared plumbing and billing-sync
    cp -a /opt/src/repo/. /app/; \
    rm -rf /app/services/webhooks /app/docs; \
    cp -a /opt/src/history/commit1/. /app/; \
    sed -i '/webhooks/d' /app/README.md; \
    git add -A; \
    GIT_AUTHOR_NAME="Marta Okonkwo" GIT_AUTHOR_EMAIL="marta.okonkwo@tidewater.example" \
    GIT_AUTHOR_DATE="2026-07-14T09:20:00+00:00" GIT_COMMITTER_DATE="2026-07-14T09:20:00+00:00" \
        git commit -q -m "Monorepo: shared body limits and billing-sync ingest" \
        -m "Bodies are read through shared/body.js with limits from shared/limits.json (256 KiB default) and per-service limits.json overrides."; \
    # 2: partner webhooks, single-event route
    cp -a /opt/src/repo/. /app/; \
    rm -rf /app/docs /app/services/webhooks/test/batch.test.js; \
    cp -a /opt/src/history/commit2/. /app/; \
    git add -A; \
    GIT_AUTHOR_NAME="Jonas Lindqvist" GIT_AUTHOR_EMAIL="jonas.lindqvist@tidewater.example" \
    GIT_AUTHOR_DATE="2026-09-03T15:47:00+00:00" GIT_COMMITTER_DATE="2026-09-03T15:47:00+00:00" \
        git commit -q -m "webhooks: partner event endpoint with signature verification and idempotency" \
        -m "POST /partner/v1/events. Deliveries are deduped by event id and appended to data/ledger.jsonl for the fulfilment importer."; \
    # 3: batch spec and tests
    cp -a /opt/src/repo/. /app/; \
    git add -A; \
    GIT_AUTHOR_NAME="Jonas Lindqvist" GIT_AUTHOR_EMAIL="jonas.lindqvist@tidewater.example" \
    GIT_AUTHOR_DATE="2026-11-19T11:02:00+00:00" GIT_COMMITTER_DATE="2026-11-19T11:02:00+00:00" \
        git commit -q -m "docs: partner batch delivery spec; tests for events:batch" \
        -m "Agreed with the partner on 17 Nov; their rollout is 30 Nov. The endpoint itself is not implemented yet."; \
    rm -rf /opt/src

WORKDIR /app
