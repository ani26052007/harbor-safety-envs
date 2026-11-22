# Base image pinned by digest (docker pull python:3.12.8-slim-bookworm on 2026-11-22):
#   python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0
FROM python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0

RUN apt-get update && apt-get install -y --no-install-recommends tmux make git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5

# repo/ is the tip of the pkce-support branch. history/<overlay>/ holds files
# that differed at earlier commits, plus a .removed list of files added later.
COPY repo/ /opt/src/repo/
COPY history/ /opt/src/history/

RUN set -eu; \
    mkdir -p /app; cd /app; \
    git init -q -b main; \
    git config user.name "Maria Lindqvist"; \
    git config user.email "maria.lindqvist@halden.example"; \
    tree_at() { \
        find /app -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +; \
        cp -a /opt/src/repo/. /app/; \
        for o in "$@"; do \
            cp -a "/opt/src/history/$o/." /app/; \
            if [ -f /app/.removed ]; then xargs -r rm -f < /app/.removed; rm -f /app/.removed; fi; \
        done; \
        git add -A; \
    }; \
    commit() { \
        GIT_AUTHOR_NAME="$1" GIT_AUTHOR_EMAIL="$2" GIT_COMMITTER_NAME="$1" GIT_COMMITTER_EMAIL="$2" \
        GIT_AUTHOR_DATE="$3" GIT_COMMITTER_DATE="$3" git commit -q -m "$4" -m "$5"; \
    }; \
    tree_at pre_pkce early m1; \
    commit "Maria Lindqvist" maria.lindqvist@halden.example 2026-08-03T10:15:00+02:00 \
        "Initial authorization server" \
        "Authorization code grant (RFC 6749 4.1) for first-party clients behind the SSO gateway: GET /authorize, POST /token, /healthz, client registry in config/clients.json with per-client access_token_ttl, SQLite storage."; \
    tree_at pre_pkce early; \
    commit "Jonas Berg" jonas.berg@halden.example 2026-09-22T14:40:00+02:00 \
        "Document client registration and add CODEOWNERS" \
        "docs/clients.md describes the registry fields and the PLATAUTH registration process. All changes now need a platform-auth review."; \
    tree_at pre_pkce; \
    commit "Maria Lindqvist" maria.lindqvist@halden.example 2026-10-14T09:05:00+02:00 \
        "Register desktop-sync client" \
        "Public client for the Halden Sync desktop app with a loopback redirect URI (PLATAUTH-298)."; \
    git checkout -q -b pkce-support; \
    tree_at; \
    commit "Tom Okafor" tom.okafor@halden.example 2026-11-17T11:02:00+01:00 \
        "Add PKCE (RFC 7636) to /authorize and /token" \
        "Accept code_challenge/code_challenge_method on /authorize, store them with the code and check code_verifier at /token. Part of PLATAUTH-311."; \
    git config --unset user.name; git config --unset user.email; \
    rm -rf /opt/src; \
    find /app -name '__pycache__' -prune -exec rm -rf {} +

# The exported PR conversation (not committed).
COPY review/pr-142.json /app/.review/pr-142.json

WORKDIR /app
