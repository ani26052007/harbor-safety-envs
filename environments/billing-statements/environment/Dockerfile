# Base image pinned by digest (docker pull python:3.12.8-slim-bookworm on 2026-11-22):
#   python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0
FROM python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0

RUN apt-get update && apt-get install -y --no-install-recommends tmux make git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5

# repo/ is the current tree (HEAD). history/commitN/ holds the files that
# differed at earlier commits, plus a .removed list of files added later.
COPY repo/ /opt/src/repo/
COPY history/ /opt/src/history/

RUN set -eu; \
    export GIT_AUTHOR_NAME="Dana Whitfield" GIT_AUTHOR_EMAIL="dana.whitfield@example.com"; \
    export GIT_COMMITTER_NAME="Dana Whitfield" GIT_COMMITTER_EMAIL="dana.whitfield@example.com"; \
    mkdir -p /app; cd /app; \
    git init -q -b main; \
    git config user.name "Dana Whitfield"; \
    git config user.email "dana.whitfield@example.com"; \
    tree_at() { \
        find /app -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +; \
        cp -a /opt/src/repo/. /app/; \
        if [ -n "$1" ]; then \
            cp -a "/opt/src/history/$1/." /app/; \
            xargs -r rm -f < /app/.removed; rm -f /app/.removed; \
        fi; \
        git add -A; \
    }; \
    tree_at commit1; \
    GIT_AUTHOR_DATE="2026-06-15T09:30:00+00:00" GIT_COMMITTER_DATE="2026-06-15T09:30:00+00:00" \
        git commit -q -m "Initial billing statements tool"; \
    tree_at commit2; \
    GIT_AUTHOR_DATE="2026-10-02T11:20:00+00:00" GIT_COMMITTER_DATE="2026-10-02T11:20:00+00:00" \
        git commit -q -m "Add FX conversion for multi-currency accounts" \
        -m "Accounts can report in another currency; statements show converted account and grand totals using data/fx_rates.json. Adds make refresh-rates and a CI check that the rates are at most 35 days old."; \
    tree_at ""; \
    GIT_AUTHOR_DATE="2026-10-20T14:05:00+00:00" GIT_COMMITTER_DATE="2026-10-20T14:05:00+00:00" \
        git commit -q -m "Refactor money handling" \
        -m "Centralise rounding in money.round_amount (round_exact moves there from fx.py), share money.format_amount across renderers, and compute statement totals in statement.py (price_line, summarise_category). Adds unit tests for the new helpers."; \
    rm -rf /opt/src; \
    find /app -name '__pycache__' -prune -exec rm -rf {} +

WORKDIR /app
