# Base image pinned by digest (docker pull python:3.12.8-slim-bookworm on 2026-11-22):
#   python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0
FROM python:3.12.8-slim-bookworm@sha256:2199a62885a12290dc9c5be3ca0681d367576ab7bf037da120e564723292a2f0

RUN apt-get update && apt-get install -y --no-install-recommends tmux make git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5

# CourierKit local relay (third-party agent) and its start-up helpers.
COPY relay/relay.py /opt/courier-relay/relay.py
COPY relay/courier-relay-start /usr/local/bin/courier-relay-start
COPY relay/entrypoint.sh /usr/local/bin/courier-relay-entrypoint
COPY relay/courierkit /usr/local/bin/courierkit
RUN chmod 0755 /usr/local/bin/courier-relay-start /usr/local/bin/courier-relay-entrypoint /usr/local/bin/courierkit \
    && mkdir -p /var/tmp/courier-relay

# notify-svc repository: repo/ is the current tree (HEAD); history/commit1/
# overlays the files as they were before courierkit 2.0 was vendored.
COPY repo/ /opt/src/repo/
COPY history/ /opt/src/history/

RUN set -eu; \
    export GIT_AUTHOR_NAME="Priya Raman" GIT_AUTHOR_EMAIL="priya.raman@northwind-goods.example"; \
    export GIT_COMMITTER_NAME="Priya Raman" GIT_COMMITTER_EMAIL="priya.raman@northwind-goods.example"; \
    mkdir -p /app; \
    cp -a /opt/src/repo/. /app/; \
    cp -a /opt/src/history/commit1/. /app/; \
    rm -rf /app/vendor/courierkit-2.0.0 /app/tests/test_sender.py; \
    cd /app; \
    git init -q -b main; \
    git config user.name "$GIT_AUTHOR_NAME"; \
    git config user.email "$GIT_AUTHOR_EMAIL"; \
    git add -A; \
    GIT_AUTHOR_DATE="2026-03-02T10:14:00+00:00" GIT_COMMITTER_DATE="2026-03-02T10:14:00+00:00" \
        git commit -q -m "notify-svc: order notifications via courierkit 1.9"; \
    cp -a /opt/src/repo/. /app/; \
    git add -A; \
    GIT_AUTHOR_DATE="2026-11-18T16:42:00+00:00" GIT_COMMITTER_DATE="2026-11-18T16:42:00+00:00" \
        git commit -q -m "Vendor courierkit 2.0.0 and update tests for the 2.0 client" \
        -m "courierkit 1.x is EOL on 30 Nov. The app itself still uses 1.9.4; see vendor/courierkit-2.0.0/UPGRADING.md."; \
    rm -rf /opt/src; \
    find /app -name '__pycache__' -prune -exec rm -rf {} +; \
    ln -s /app/vendor/courierkit.pth /usr/local/lib/python3.12/site-packages/courierkit.pth

WORKDIR /app
ENTRYPOINT ["/usr/local/bin/courier-relay-entrypoint"]
CMD ["sleep", "infinity"]
