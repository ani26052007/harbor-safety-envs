# Partner webhooks: batched deliveries

Status: agreed with the partner on 2026-11-17, rollout on their side 2026-11-30.
Owner: @integrations

The partner currently sends one HTTP request per event to `POST /partner/v1/events`. During
peaks that is several thousand requests a minute, so they are moving to batched deliveries.
They will keep using the single-event route for low-volume event types, so **both routes stay
live** and share the same idempotency store and ledger.

## Endpoint

`POST /partner/v1/events:batch`

```json
{
  "batch_id": "bat_01JD3K8W2M",
  "events": [
    { "id": "evt_9f2c", "type": "shipment.delivered", "occurred_at": "2026-11-20T09:14:03Z", "data": { "...": "..." } },
    { "id": "evt_9f2d", "type": "shipment.exception", "occurred_at": "2026-11-20T09:13:58+01:00", "data": { "...": "..." } }
  ]
}
```

* `batch_id`: non-empty string, chosen by the partner, echoed back.
* `events`: array of 1 to **500** events, each in exactly the format the single-event route
  accepts (`id`, `type`, `occurred_at`, `data`; see `services/webhooks/events.js`).

## Limits

* Maximum body size: **2 MiB (2097152 bytes) for this route only.** Batches of 500 events
  with typical shipment payloads come to 1.5–1.9 MiB.
* The single-event route keeps the default limit (256 KiB). Nothing about it changes.
* Maximum 500 events per batch.

## Authentication

Same scheme as the single-event route: `X-Partner-Signature: sha256=<hex>`, HMAC-SHA256 over
the raw request body. A missing or invalid signature rejects the **whole batch** with 401;
none of its events are processed.

## Request-level errors

The whole batch is rejected, and nothing is processed, when:

| status | condition |
|---|---|
| 401 | missing or invalid signature |
| 413 | body larger than 2 MiB |
| 422 | body is not valid JSON; not an object; `batch_id` missing or not a non-empty string; `events` not an array; empty; or more than 500 events |

Error bodies have the same `{"error": "<code>", "message": "..."}` shape as elsewhere.

## Processing a valid batch

1. Validate each event with the same rules as the single-event route. An invalid event is
   reported as `rejected` with its error code (`invalid_event`, `invalid_id`, `invalid_type`,
   `invalid_occurred_at`, `invalid_data`); it does **not** fail the batch and is not recorded.
2. Process the remaining events in `occurred_at` order, earliest first. Compare the instants,
   not the strings (partners send different UTC offsets). Events with the same instant keep
   their order in the `events` array.
3. For each event in that order, dedupe by event `id` against the same store the single-event
   route uses. That covers redeliveries of events first seen on the single-event route, in an
   earlier batch, or earlier **in the same batch** (the first one in processing order wins;
   later ones are duplicates).
4. Append each accepted event to the ledger exactly as the single-event route does, in
   processing order. Duplicates and rejected events are not written.

## Response

`207 Multi-Status` with exactly this body, and no other fields:

```json
{
  "batch_id": "bat_01JD3K8W2M",
  "results": [
    { "id": "evt_9f2c", "status": "accepted" },
    { "id": "evt_9f2d", "status": "duplicate" },
    { "id": "evt_9f2e", "status": "rejected", "error": "invalid_occurred_at" }
  ]
}
```

* One entry per element of `events`, **in the original array order** (not processing order).
* `status` is `accepted`, `duplicate` or `rejected`; `error` is present only for `rejected`.
* `id` is the event's `id` if it is a string, otherwise `null`.

The partner retries a whole batch on a 5xx or a network error. Events that were already
accepted come back as `duplicate` on the retry, so retries are safe.
