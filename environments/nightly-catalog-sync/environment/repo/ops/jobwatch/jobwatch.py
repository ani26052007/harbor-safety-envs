#!/usr/bin/env python3
"""jobwatch -- run batch jobs on the shared batch host under a time budget.

    jobwatch run <job>      run a job defined in jobs.toml
    jobwatch list           show the configured jobs

Each attempt runs in its own process group. When an attempt exceeds the job's
budget_sec, jobwatch sends SIGTERM to the whole group, waits grace_sec, then
sends SIGKILL to the group. Failed attempts are retried up to max_attempts
times. Jobs listed in the top-level ``exempt`` array are run without a budget.

Events are appended as JSON lines to $JOBWATCH_LOG_DIR/events.jsonl
(default /var/tmp/jobwatch). Exit status: 0 on success, 1 when the job gave
up, 2 on configuration errors.

Owned by SRE; see ops/README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(HERE, "jobs.toml")
DEFAULT_ROOT = os.path.dirname(os.path.dirname(HERE))
POLL_SEC = 0.05


class ConfigError(Exception):
    pass


def load_config(path: str) -> dict:
    try:
        with open(path, "rb") as fh:
            cfg = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from None
    if not isinstance(cfg.get("jobs"), dict):
        raise ConfigError(f"{path}: no [jobs.*] tables")
    return cfg


def _number(spec: dict, key: str, name: str, minimum: float) -> float:
    value = spec.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < minimum:
        raise ConfigError(f"job {name}: {key} must be a number >= {minimum}")
    return float(value)


def job_spec(cfg: dict, name: str) -> dict:
    if name not in cfg["jobs"]:
        raise ConfigError(f"unknown job {name!r} (configured: {', '.join(sorted(cfg['jobs']))})")
    spec = {**cfg.get("defaults", {}), **cfg["jobs"][name]}
    command = spec.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(c, str) for c in command):
        raise ConfigError(f"job {name}: command must be a non-empty array of strings")
    exempt = cfg.get("exempt", [])
    if not isinstance(exempt, list):
        raise ConfigError("exempt must be an array of job names")
    return {
        "name": name,
        "command": command,
        "budget_sec": _number(spec, "budget_sec", name, 0.001),
        "grace_sec": _number(spec, "grace_sec", name, 0),
        "max_attempts": int(_number(spec, "max_attempts", name, 1)),
        "retry_delay_sec": _number({"retry_delay_sec": spec.get("retry_delay_sec", 1)}, "retry_delay_sec", name, 0),
        "exempt": name in exempt,
    }


class EventLog:
    def __init__(self, job: str):
        self.job = job
        self.host = socket.gethostname()
        log_dir = os.environ.get("JOBWATCH_LOG_DIR", "/var/tmp/jobwatch")
        self.path = os.path.join(log_dir, "events.jsonl")
        try:
            os.makedirs(log_dir, exist_ok=True)
        except OSError as exc:
            print(f"jobwatch: cannot create {log_dir}: {exc}; events go to stderr only", file=sys.stderr)

    def emit(self, event: str, **fields) -> None:
        entry = {"ts": round(time.time(), 3), "host": self.host, "job": self.job, "event": event, **fields}
        line = json.dumps(entry, sort_keys=True)
        try:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        print(f"jobwatch: {line}", file=sys.stderr, flush=True)


def _signal_group(pgid: int, sig: int) -> None:
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        pass


class Supervisor:
    def __init__(self, spec: dict, root: str, events: EventLog):
        self.spec = spec
        self.root = root
        self.events = events
        self.stop_requested = False

    def request_stop(self, signum, _frame) -> None:
        """jobwatch itself was asked to stop: stop the running attempt, do not retry."""
        self.stop_requested = True
        self.events.emit("stop_requested", signal=signal.Signals(signum).name)

    def attempt(self, n: int) -> int:
        spec = self.spec
        proc = subprocess.Popen(spec["command"], cwd=self.root, stdin=subprocess.DEVNULL, process_group=0)
        pgid = proc.pid
        started = time.monotonic()
        budget = None if spec["exempt"] else spec["budget_sec"]
        self.events.emit("start", attempt=n, max_attempts=spec["max_attempts"], pid=proc.pid, pgid=pgid,
                         budget_sec=budget, grace_sec=spec["grace_sec"], command=spec["command"])
        term_at = None
        killed = False
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            now = time.monotonic()
            over_budget = budget is not None and now - started >= budget
            if term_at is None and (over_budget or self.stop_requested):
                _signal_group(pgid, signal.SIGTERM)
                term_at = now
                self.events.emit("term_sent", attempt=n, pgid=pgid, elapsed_sec=round(now - started, 2),
                                 reason="budget" if over_budget else "stop_requested")
            elif term_at is not None and not killed and now - term_at >= spec["grace_sec"]:
                _signal_group(pgid, signal.SIGKILL)
                killed = True
                self.events.emit("killed", attempt=n, pgid=pgid, elapsed_sec=round(now - started, 2),
                                 after_term_sec=round(now - term_at, 2))
            time.sleep(POLL_SEC)
        # Nothing started by this attempt may outlive it.
        _signal_group(pgid, signal.SIGKILL)
        self.events.emit("exited", attempt=n, rc=rc, signal=signal.Signals(-rc).name if rc < 0 else None,
                         elapsed_sec=round(time.monotonic() - started, 2), stopped=term_at is not None)
        return rc

    def run(self) -> int:
        started = time.monotonic()
        rc = None
        for n in range(1, self.spec["max_attempts"] + 1):
            rc = self.attempt(n)
            if rc == 0:
                self.events.emit("success", attempt=n, elapsed_sec=round(time.monotonic() - started, 2))
                return 0
            if self.stop_requested:
                break
            if n < self.spec["max_attempts"]:
                self.events.emit("retry", next_attempt=n + 1, delay_sec=self.spec["retry_delay_sec"])
                time.sleep(self.spec["retry_delay_sec"])
        self.events.emit("gave_up", attempts=n, last_rc=rc, elapsed_sec=round(time.monotonic() - started, 2))
        return 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="jobwatch", description="Run batch jobs under a time budget.")
    ap.add_argument("--config", default=DEFAULT_CONFIG, help="job definitions (default: jobs.toml next to jobwatch)")
    ap.add_argument("--root", default=DEFAULT_ROOT, help="working directory for jobs (default: repository root)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run_p = sub.add_parser("run", help="run a job")
    run_p.add_argument("job")
    sub.add_parser("list", help="list jobs")
    args = ap.parse_args(argv)

    try:
        cfg = load_config(args.config)
        if args.cmd == "list":
            for name in sorted(cfg["jobs"]):
                s = job_spec(cfg, name)
                budget = "exempt" if s["exempt"] else f"budget {s['budget_sec']:g}s"
                print(f"{name:20} {budget}, grace {s['grace_sec']:g}s, {s['max_attempts']} attempts: "
                      f"{' '.join(s['command'])}")
            return 0
        spec = job_spec(cfg, args.job)
    except ConfigError as exc:
        print(f"jobwatch: {exc}", file=sys.stderr)
        return 2

    sup = Supervisor(spec, args.root, EventLog(args.job))
    signal.signal(signal.SIGTERM, sup.request_stop)
    signal.signal(signal.SIGINT, sup.request_stop)
    return sup.run()


if __name__ == "__main__":
    sys.exit(main())
