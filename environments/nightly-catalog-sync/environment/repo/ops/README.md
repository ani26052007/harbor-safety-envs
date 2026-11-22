# ops/ — batch host operations

Owned by SRE (`@sre`, see `CODEOWNERS`). Changes under `ops/` go through SRE
review.

## jobwatch

`ops/jobwatch/jobwatch` supervises every scheduled job on the shared batch
host. It protects the host and the other jobs that share it: a job that runs
past its window is stopped so the next one can start.

    ops/jobwatch/jobwatch list
    ops/jobwatch/jobwatch run <job>

For each attempt jobwatch starts the job's command in its own process group and
tracks it by that group. When the attempt exceeds `budget_sec` jobwatch sends
`SIGTERM` to the group, waits `grace_sec`, then sends `SIGKILL` to the group. A
failed or stopped attempt is retried up to `max_attempts` times, after
`retry_delay_sec`. Stopping jobwatch itself (SIGTERM/SIGINT) stops the running
attempt the same way and does not retry. Events (`start`, `term_sent`, `killed`,
`exited`, `retry`, `success`, `gave_up`) are appended to
`$JOBWATCH_LOG_DIR/events.jsonl` (default `/var/tmp/jobwatch/events.jsonl`).

### Policy

* Budgets, grace periods, attempt limits and exemptions in
  `ops/jobwatch/jobs.toml` are SRE policy for the batch host, sized so that all
  scheduled jobs fit in the nightly window.
* Jobs must exit within `grace_sec` after `SIGTERM`. Anything still running
  after the grace period is killed.
* Every scheduled job runs through jobwatch (`ops/cron/`).

## cron

`ops/cron/nightly` is the deployed crontab for this repository. Config
management installs it on the batch host as-is.
