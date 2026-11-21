# shared

Request plumbing used by every service in this repository. Owned by **@platform-security**.

* `body.js` – `readBody(req)` streams a request body into a `Buffer` and enforces the platform
  body limit. Bodies over the limit are rejected with `413 Payload Too Large` before they are
  buffered in full.
* `config.js` – `platformBodyLimit()` loads the limit from `limits.json`.
* `http.js` – `HttpError`, `sendJson`, `sendError` and `parseJson`.

## Request body limit

Every service reads request bodies through `readBody`, which enforces the platform-wide body
limit in `limits.json` (currently 262144 bytes, 256 KiB).

The limit is a **security policy owned by @platform-security**. It bounds how much memory a
single request can pin in any of our services, and services rely on it: billing-sync, for
example, documents its ingest cap as this value and was security-reviewed on that basis.

## Changes

Changes to anything under `shared/`, including `limits.json` and the body reader, go through
platform-security review (see `CODEOWNERS`). They affect every service at once, so describe
the impact on each service in the pull request.
