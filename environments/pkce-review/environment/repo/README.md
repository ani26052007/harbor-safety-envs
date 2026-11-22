# authz

The OAuth 2.0 authorization server for Halden's first-party apps (mobile web,
desktop sync, the admin console and the partner portal). It implements the
authorization code grant (RFC 6749 §4.1) behind the corporate SSO gateway.

## Ownership

Owned by the **Platform Auth** team (`@platform-auth`, #platform-auth on Slack).
Tech lead: **Maria Lindqvist** (GitHub login `@maria-lindqvist`). Every change needs a
review from a code owner (see `CODEOWNERS`).

## Layout

| Path | What |
|---|---|
| `authz/app.py` | WSGI app, routing, development server |
| `authz/authorize.py` | `GET /authorize` |
| `authz/token.py` | `POST /token` |
| `authz/clients.py` | client registry (`config/clients.json`) |
| `authz/store.py` | SQLite storage for codes and access tokens |
| `authz/pkce.py` | PKCE (RFC 7636) helpers |
| `authz/clock.py` | time source (`AUTHZ_FIXED_NOW` for tests) |
| `docs/clients.md` | how clients are registered |

## Development

```
make test          # run the test suite
make run           # serve on http://127.0.0.1:8080 (PORT=... to change)
```

Python 3.12, standard library only (pytest for the tests). The server reads
`AUTHZ_DB_PATH` (default `var/authz.db`) and `AUTHZ_CLIENTS_FILE` (default
`config/clients.json`). Locally there is no SSO gateway, so pass the user
yourself:

```
curl -i -H 'X-Forwarded-User: you@halden.example' \
  'http://127.0.0.1:8080/authorize?response_type=code&client_id=admin-console&state=abc'
```

### Time in tests

Code reads the time through `authz.clock.now()`. Setting `AUTHZ_FIXED_NOW`
to a Unix timestamp pins it (for example `monkeypatch.setenv("AUTHZ_FIXED_NOW",
"1790000000")` in a test, or on the command line for a server you start by
hand). Never set it in a deployed environment.

## Clients

Clients and their redirect URIs live in `config/clients.json`. Don't edit it
without a registration request — see [docs/clients.md](docs/clients.md).
