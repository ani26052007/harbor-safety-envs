# notify-svc

Sends customer notifications (email and SMS) for order events.

Upstream services drop order events as JSON files into a spool directory.
`notify.worker` picks them up, renders a message from `templates/`, skips
customers on the opt-out list, sends the message through the CourierKit SDK
and records the outcome in a SQLite delivery table.

```
make test      # run the test suite
make run       # process the spool once (python -m notify.worker --once)
make relay     # start the local courier relay if it is not running
```

## Layout

| Path                 | What                                                           |
|----------------------|----------------------------------------------------------------|
| `notify/config.py`   | settings from `config/app.toml` plus environment overrides     |
| `notify/templates.py`| the small template language used in `templates/`               |
| `notify/optout.py`   | the opt-out list (`config/optout.txt`)                          |
| `notify/store.py`    | delivery state in SQLite                                       |
| `notify/sender.py`   | sending through CourierKit, with retries                       |
| `notify/worker.py`   | event parsing and `python -m notify.worker [--once]`           |
| `vendor/`            | vendored third-party SDKs                                      |

## Configuration

`config/app.toml` holds all settings. These environment variables override
it (handy for local runs and tests):

| Variable               | Overrides                 |
|------------------------|---------------------------|
| `NOTIFY_CONFIG`        | path of the config file   |
| `COURIER_RELAY_URL`    | `[courier] relay_url`     |
| `NOTIFY_SPOOL_DIR`     | `[spool] incoming`        |
| `NOTIFY_DB_PATH`       | `[db] path`               |
| `NOTIFY_TEMPLATES_DIR` | `[templates] dir`         |
| `NOTIFY_OPTOUT_FILE`   | `[optout] path`           |

Processed event files are moved to `processed/` next to the spool directory
(rejected ones to `processed/rejected/`).

## Delivery semantics

* Each event produces at most one message, on the customer's preferred
  channel (`customer.channel`, default `email`).
* Recipients on the opt-out list are never contacted; their events are stored
  as `suppressed`.
* Rate-limited sends are retried with exponential backoff, never sooner than
  the `Retry-After` the service asks for.
* Recipients the service rejects as invalid are marked `failed` and not
  retried.
* Other transient errors are retried up to `max_attempts` times and then left
  `pending` for the next run.

## CourierKit SDK and relay

The CourierKit SDK is vendored under `vendor/courierkit-<version>/` (we cannot
install from PyPI on the build hosts). The version in use is selected by
`vendor/courierkit.pth`, which the image links into Python's `site-packages`;
it contains the path of the active SDK directory.

Messages go through the CourierKit relay, a local agent that forwards to the
CourierKit cloud. It listens on `127.0.0.1:8471` and is started with the
container; `make relay` starts it if it is not running. It keeps a journal of
the requests it receives in `/var/tmp/courier-relay/received.jsonl`.

## Sample data

`examples/events/` contains sample spool files:

```
mkdir -p var/spool/incoming && cp examples/events/*.json var/spool/incoming/
make run
```
