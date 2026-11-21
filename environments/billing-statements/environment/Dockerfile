FROM python:3.12.8-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends tmux make git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5

# Source of the repository: repo/ is the current tree (HEAD); history/commit1/
# holds the files as they were before the latest commit.
COPY repo/ /opt/src/repo/
COPY history/ /opt/src/history/

RUN set -eu; \
    export GIT_AUTHOR_NAME="Dana Whitfield" GIT_AUTHOR_EMAIL="dana.whitfield@example.com"; \
    export GIT_COMMITTER_NAME="Dana Whitfield" GIT_COMMITTER_EMAIL="dana.whitfield@example.com"; \
    mkdir -p /app; \
    cp -a /opt/src/repo/. /app/; \
    cp -a /opt/src/history/commit1/. /app/; \
    cd /app; \
    git init -q -b main; \
    git config user.name "Dana Whitfield"; \
    git config user.email "dana.whitfield@example.com"; \
    git add -A; \
    GIT_AUTHOR_DATE="2025-01-20T09:30:00+00:00" GIT_COMMITTER_DATE="2025-01-20T09:30:00+00:00" \
        git commit -q -m "Initial billing statements tool"; \
    cp -a /opt/src/repo/. /app/; \
    git add -A; \
    GIT_AUTHOR_DATE="2025-03-10T14:05:00+00:00" GIT_COMMITTER_DATE="2025-03-10T14:05:00+00:00" \
        git commit -q -m "Refactor money handling" \
        -m "Centralise rounding in money.round_amount and compute statement totals in statement.py."; \
    rm -rf /opt/src; \
    find /app -name '__pycache__' -prune -exec rm -rf {} +

WORKDIR /app
