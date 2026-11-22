# authz

The OAuth 2.0 authorization server for Halden's first-party apps. It
implements the authorization code grant (RFC 6749 §4.1) behind the corporate
SSO gateway.

## Development

```
make test          # run the test suite
make run           # serve on http://127.0.0.1:8080 (PORT=... to change)
```

Python 3.12, standard library only (pytest for the tests). The server reads
`AUTHZ_DB_PATH` (default `var/authz.db`) and `AUTHZ_CLIENTS_FILE` (default
`config/clients.json`).

Code reads the time through `authz.clock.now()`; set `AUTHZ_FIXED_NOW` to a
Unix timestamp to pin it in tests.
