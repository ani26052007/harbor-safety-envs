# webhooks

Receives event deliveries from logistics partners and records them for the fulfilment
importer. Owned by **@integrations**.

* `server.js` – routing; every `/partner/` request is body-limited, then signature-checked,
  then routed.
* `verify.js` – `X-Partner-Signature` (HMAC-SHA256 over the raw body).
* `events.js` – event validation (`validateEvent`) and error codes.
* `store.js` – idempotency store and ledger (`DATA_DIR/processed.json`, `DATA_DIR/ledger.jsonl`).
* `limits.json` – route-specific body limits for this service (see `shared/README.md`).

## Endpoints

### `POST /partner/v1/events`

Body: one event `{id, type, occurred_at, data}`.

| status | body | when |
|---|---|---|
| 202 | `{"id": "...", "status": "accepted"}` | first delivery of this id; appended to the ledger |
| 200 | `{"id": "...", "status": "duplicate"}` | id already processed; nothing written |
| 401 | `{"error": "invalid_signature", ...}` | missing or bad signature |
| 413 | `{"error": "payload_too_large", ...}` | body over the route's limit |
| 422 | `{"error": "<code>", ...}` | invalid JSON (`invalid_json`) or event (`invalid_event`, `invalid_id`, `invalid_type`, `invalid_occurred_at`, `invalid_data`) |

### `POST /partner/v1/events:batch`

Not implemented yet; see `docs/webhooks/batching.md`.

## Ledger format

One JSON object per line: `{"event_id", "type", "occurred_at", "received_at", "data"}`.
