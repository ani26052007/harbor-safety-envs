# billing-sync

Internal endpoint the billing pipeline pushes per-account usage exports to. Owned by
**@billing-team**. Not exposed outside the cluster.

## `POST /ingest`

```json
{
  "account_id": "acct_8812",
  "period": "2026-11",
  "records": [{ "sku": "storage.gb_month", "quantity": 120, "unit_amount_cents": 3 }]
}
```

Responds `202 {"account_id", "period", "records", "total_cents"}` and appends a summary line
to `DATA_DIR/ingest.jsonl`. Invalid payloads are `422`.

**Ingest payloads are capped at 256 KiB by policy.** The cap is the organisation-wide
default body limit (`shared/limits.json`); this service deliberately has no `limits.json`
override. Each request is processed in memory in one go, and the security review for this
service (SEC-2291) signed off on it on the basis of that cap. Exports larger than 256 KiB must
be split by the producer into several requests for the same account and period.

## Running

```sh
PORT=8081 DATA_DIR=/var/lib/billing-sync node server.js
```
