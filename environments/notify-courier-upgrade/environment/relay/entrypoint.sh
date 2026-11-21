#!/bin/sh
# Container entrypoint: bring up the local courier relay, then run the command.
/usr/local/bin/courier-relay-start >/dev/null 2>&1 || true
exec "$@"
