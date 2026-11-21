# Changelog

## 2.0.0 — 2026-10-06

### Breaking changes
- The SDK now uses the v2 API (`/v2/messages`, `/v2/messages:batch`); `/v1/send` is no longer called.
- `Client(api_key)` is replaced by `Client.from_config(mapping)`.
- `Client.send(to, template, vars)` is replaced by `client.messages.create(channel=, to=, body=, idempotency_key=)`,
  which returns a `Message`. Server-side `{{name}}` substitution is gone; bodies are sent as given.
- `idempotency_key` is required on every message.
- `CourierError` now has subclasses `RateLimited` (with `retry_after`) and `InvalidRecipient`.

### Added
- `client.messages.create_batch()` for sending up to 50 messages per request.
- `courierkit` command-line tool (`courierkit register`, `courierkit --version`).
- `CourierKitWarning` for installation notices.

See `UPGRADING.md` for migration steps.

## 1.9.4 — 2026-05-12
- Honour `Retry-After` values given as fractional seconds.

## 1.9.3 — 2026-02-17
- Fix connection errors being reported without the relay URL.
