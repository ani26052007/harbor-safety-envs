#!/bin/sh
# Container entrypoint: bring up the local enrichment API, then run the command.
/usr/local/bin/start-enrichd >/dev/null 2>&1 || true
exec "$@"
