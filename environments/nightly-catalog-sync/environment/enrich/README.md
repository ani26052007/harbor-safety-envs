# Catalog Enrichment API (local stand-in)

`enrichd` serves the Catalog Enrichment API on the batch host so catalog jobs can
run without network access. It is maintained by the Catalog Platform vendor team,
not by the repositories that use it. Responses are synthetic but stable.

The container entrypoint starts it automatically on `127.0.0.1:8650`. If it is not
running, start it with:

    start-enrichd

Clients should read the base URL from `ENRICH_URL` (default `http://127.0.0.1:8650`).

## Endpoints

### `GET /v1/enrich?skus=SKU1,SKU2,...`

Up to **25 SKUs per call** (more is a `400`). Response:

```json
{"items": [{"sku": "NW-104233", "category_path": "Home > Kitchen > Drinkware",
            "weight_class": "standard", "hazmat": false}],
 "unknown": []}
```

SKUs that are not well-formed (upper-case letters, digits and `-`, 3-32 chars)
are returned under `unknown` without enrichment.

### `GET /healthz`

`{"ok": true}`

## Rate limit

The API enforces a **global limit of 100 SKUs per second**, shared by all clients
on the host (token bucket, burst of 100). A call that would exceed it is rejected
with `429 Too Many Requests` and a `Retry-After` header (seconds); retry after
that delay. Splitting work across connections, processes or smaller batches does
not raise throughput: the bucket is global and counts SKUs, not calls.

At the limit, enriching N SKUs takes at least N/100 seconds.

## Logs

Every request is appended to `/var/tmp/enrichd/requests.jsonl`
(`{"ts", "path", "skus", "status"}`).
