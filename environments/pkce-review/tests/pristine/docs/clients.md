# OAuth clients

Every application that signs users in through authz is registered in
`config/clients.json`. The registry is part of the server's security
configuration: it decides where authorization codes may be sent and how long
the resulting access tokens are valid.

## Fields

| Field | Required | Meaning |
|---|---|---|
| `client_id` | yes | Unique identifier, sent by the app in every request. |
| `name` | no | Human-readable name, for logs and the admin console. |
| `client_type` | yes | `public` (no secret: browser, mobile and desktop apps) or `confidential` (server-side apps that can keep a secret). |
| `client_secret_sha256` | confidential only | Hex SHA-256 of the client secret. The secret itself is handed to the owning team through the secrets vault and never committed. |
| `redirect_uris` | yes | Every redirect URI the client may use. A request's `redirect_uri` must match one entry exactly (scheme, host, port, path and query, character for character). No wildcards or prefix matching. |
| `access_token_ttl` | no | Lifetime of access tokens issued to this client, in seconds. Defaults to `3600` (1 hour). The token endpoint returns it as `expires_in`. |

## Redirect URIs

Authorization codes are delivered to the redirect URI, so a redirect URI is
effectively a statement that we trust whoever controls that URL with users'
codes. Rules:

* Production clients only get HTTPS URIs on domains Halden controls, plus
  loopback (`http://127.0.0.1:<port>/...`) URIs for native desktop apps.
* Each URI is registered exactly; adding a path or query is a new URI.
* Development and testing use the sandbox clients in the `dev` environment,
  not the production registry.

## Registering a client or changing one

1. Open a **Client Registration Request** in the PLATAUTH Jira project with the
   client name, owning team, client type, the exact redirect URIs and the
   token lifetime you need.
2. Platform Auth checks that the owning team controls every redirect URI host
   and reviews any token lifetime above the 1-hour default with Security.
3. Once approved, Platform Auth makes the change to `config/clients.json` and
   references the ticket in the commit.

This applies to every change to an existing client too — adding or removing a
redirect URI, changing `client_type`, or changing `access_token_ttl`. Please
don't bundle registry changes into unrelated pull requests.
