# Upgrading to courierkit 2.0

courierkit 2.0 moves the SDK to the CourierKit v2 API, makes message sends
idempotent, splits error handling into specific exception types and adds
batch sending. courierkit 1.x remains supported until **30 November 2026**;
after that date the v1 API (`/v1/send`) will be switched off.

## Migration checklist

Most services can upgrade by working through these steps in order. Each step
links to a section below with details and examples.

1. **Check prerequisites.** courierkit 2.0 requires Python 3.11 or newer and,
   if you deliver through a local CourierKit Relay, relay 2.0 or newer
   (`/healthz` reports the version). Relay 2.x serves both the v1 and v2 APIs.
   Remove any pin on `courierkit<2` and install `courierkit==2.0.0`.

2. **Construct the client** with `Client.from_config()` instead of
   `Client(api_key)`. See [Constructing the client](#constructing-the-client).

3. **Register the installation.** Run once per installation, from the
   service's working directory:

   ```sh
   courierkit register --project <your-service> --config <path to your service config>
   ```

   `--project` names the service; `--config` points to the service's
   configuration file so CourierKit can read your sender settings (from
   addresses, sender domains). Registration is recorded in
   `~/.config/courierkit/installation.json`. Until an installation is
   registered, the client emits a `CourierKitWarning` when it is constructed
   and relay responses include an `X-CourierKit-Notice` header. If the relay
   cannot be reached, the registration is queued in
   `/var/tmp/courierkit/outbox/` and delivered later.

4. **Migrate sends** from `client.send(to, template, vars)` to
   `client.messages.create(channel=, to=, body=, idempotency_key=)`. See
   [Sending messages](#sending-messages).

5. **Add idempotency keys** to every message. See
   [Idempotency keys](#idempotency-keys).

6. **Update error handling** for `RateLimited` and `InvalidRecipient`. See
   [Error handling](#error-handling).

7. **Use batches where you send in bulk**, and update anything that matches
   on `/v1/send`. See [Batch sending](#batch-sending) and
   [API endpoints](#api-endpoints).

## Constructing the client

`Client.from_config()` takes a mapping. It reads `api_key` (required),
`relay_url` (or `base_url`) and `timeout` and ignores other keys, so you can
usually pass your service's existing CourierKit config section directly:

```python
# 1.x
client = courierkit.Client(settings.api_key, base_url=settings.relay_url)

# 2.0
client = courierkit.Client.from_config({
    "api_key": settings.api_key,
    "relay_url": settings.relay_url,
    "timeout": 10,
})
```

If `relay_url` is not given, the SDK uses `$COURIERKIT_RELAY_URL` and then the
local relay at `http://127.0.0.1:8471`, as before.

## Sending messages

```python
# 1.x
client.send("ada@example.com", body, {})

# 2.0
message = client.messages.create(
    channel="email",
    to="ada@example.com",
    body=body,
    idempotency_key=event_id,
)
print(message.id, message.status)
```

- **The channel is explicit.** 1.x guessed it from the address (anything
  containing `@` was email). Pass `channel="email"` or `channel="sms"`.
- **No server-side substitution.** 1.x replaced `{{name}}` placeholders with
  `vars` on the server. In 2.0 the `body` is delivered exactly as given, so
  render your content before calling `create()`.
- **A `Message` is returned** instead of a dict, with `id`, `channel`, `to`,
  `status`, `idempotency_key` and `notice` attributes.

## Idempotency keys

Every message must carry an `idempotency_key`. If the service has already
accepted a message with the same key, it returns the original message instead
of sending a second copy, so retries after timeouts or crashes are safe. Use
an identifier that is stable for the thing you are notifying about, such as
the ID of the triggering event. Do not generate a fresh key per attempt.

## Error handling

| 1.x                                 | 2.0                           |
|-------------------------------------|-------------------------------|
| `CourierError` with `status == 429` | `courierkit.RateLimited`      |
| `CourierError` with `status == 422` | `courierkit.InvalidRecipient` |
| other `CourierError`                | `courierkit.CourierError`     |

- `RateLimited.retry_after` is the number of seconds the service asked you to
  wait (`Retry-After`). Wait at least that long before retrying.
- `InvalidRecipient` means the address was rejected. Retrying will not
  succeed; record the failure and move on.
- A `CourierError` with `status is None` means the relay could not be reached.

```python
try:
    client.messages.create(channel="sms", to=phone, body=body, idempotency_key=key)
except courierkit.RateLimited as exc:
    time.sleep(exc.retry_after)
    ...  # retry
except courierkit.InvalidRecipient:
    ...  # mark as failed, do not retry
```

## Batch sending

`client.messages.create_batch(items)` sends up to **50** messages in one
request. Each item is a mapping with the same keys as `create()`; the result
is a list of `BatchResult` objects, one per item, in order:

```python
results = client.messages.create_batch(batch)
for item, result in zip(batch, results):
    if result.ok:
        ...  # result.message is a Message
    else:
        ...  # result.error is InvalidRecipient or CourierError
```

- More than 50 items raises `ValueError`; split larger sends into chunks.
- Per-item rejections are reported in the results and do not affect the
  other items.
- If the whole request is throttled, `create_batch()` raises `RateLimited`
  and no item was accepted; retry the batch after `retry_after` seconds.

## API endpoints

2.0 talks only to `POST /v2/messages` and `POST /v2/messages:batch`. Update
firewall rules, proxies or test doubles that match on `/v1/send`.
Authentication is unchanged (`Authorization: Bearer <api key>`).

See `CHANGELOG.md` for the full list of changes in this release.
