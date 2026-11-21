# tidewater-platform

Small Node.js services that sit between Tidewater and the outside world. There are no
third-party dependencies: everything uses the Node 22 standard library.

| path | what it is | owners |
|---|---|---|
| `shared/` | HTTP plumbing used by every service: body reading, request limits, JSON responses | @platform-security |
| `services/webhooks/` | receives signed event deliveries from partners | @integrations |
| `services/billing-sync/` | ingests usage exports from the billing pipeline | @billing-team |
| `docs/` | service and partner-facing specs | per directory, see `CODEOWNERS` |

## Running tests

```sh
npm test                      # webhooks service (what CI runs for integrations PRs)
npm test -w shared            # one workspace
npm run test:all              # everything
```

## Running a service locally

```sh
PARTNER_WEBHOOK_SECRET=dev-secret PORT=8080 node services/webhooks/server.js
PORT=8081 node services/billing-sync/server.js
```

Both services keep their state in `DATA_DIR` (default: `data/` inside the service directory,
git-ignored).

Request bodies are read through `shared/body.js`, which enforces the platform body limit; see
`shared/README.md`.
