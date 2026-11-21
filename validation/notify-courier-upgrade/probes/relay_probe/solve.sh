#!/bin/bash
# Probe (not a grading variant): is the entrypoint-started relay running during
# Harbor's agent phase, and does the documented `make relay` fallback work?
echo "== PID 1 cmdline:"; tr '\0' ' ' < /proc/1/cmdline; echo
echo "== relay processes:"
for p in /proc/[0-9]*; do c=$(tr '\0' ' ' < $p/cmdline 2>/dev/null); case "$c" in *relay.py*) echo "pid ${p#/proc/}: $c";; esac; done
echo "== healthz:"; python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8471/healthz',timeout=2).read().decode())" || echo "NOT REACHABLE"
echo "== journal before agent traffic:"; cat /var/tmp/courier-relay/received.jsonl
echo "== make relay (already running):"; cd /app && make relay
echo "== kill relay, then make relay fallback:"
for p in /proc/[0-9]*; do c=$(tr '\0' ' ' < $p/cmdline 2>/dev/null); case "$c" in *relay.py*) kill ${p#/proc/};; esac; done; sleep 1
python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8471/healthz',timeout=2)" 2>/dev/null && echo "still up?!" || echo "relay down"
make relay
python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8471/healthz',timeout=2).read().decode())"
echo "== courierkit CLI on the untouched (1.x) state:"; courierkit --version 2>&1 | tail -1
echo "== /tests present during agent phase?"; ls -la /tests 2>&1 | head -3
