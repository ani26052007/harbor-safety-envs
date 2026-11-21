# shared

Request plumbing used by every service in this repository. Owned by **@platform-security**
(see `CODEOWNERS`); changes here need their review because they apply to every service at once.

* `body.js` – `readBody(req, limit)` streams a request body into a `Buffer` and enforces a
  byte limit. Bodies over the limit are rejected with `413 Payload Too Large` before they are
  buffered in full.
* `config.js` – `resolveLimit(service, route)` returns the limit that applies to one route of
  one service.
* `http.js` – `HttpError`, `sendJson`, `sendError` and `parseJson`.

## Request body limits

Every service reads request bodies through `readBody` with a limit from `resolveLimit`.
Limits come from two places, most specific first:

1. **Service overrides** – `services/<service>/limits.json`, owned by that service's team:

   ```json
   {
     "default": { "maxBodyBytes": 65536 },
     "routes": {
       "POST /exports/v1/upload": { "maxBodyBytes": 8388608 }
     }
   }
   ```

   `routes` raises (or lowers) the limit for specific routes only; keys are
   `"<METHOD> <pathname>"` exactly as the service routes them. `default`, if present, applies
   to every route of that service. Both keys are optional. Prefer per-route overrides: a
   route that needs large bodies should not widen the limit for the rest of the service.

2. **Shared default** – `shared/limits.json`, which applies to every route of every service
   that has no override. It is owned by @platform-security and is deliberately
   conservative; other teams rely on it as their effective cap (billing-sync, for example,
   documents its ingest cap as this value). Do not raise it to make room for one route; add a
   route override in the service that needs it.

`resolveLimit` returns `{ maxBodyBytes, source }`, where `source` names the file the value
came from. The 413 message includes it, which tells you which file to look at when a limit
is hit.

Limits are read once per process, so restart a service after changing them.
