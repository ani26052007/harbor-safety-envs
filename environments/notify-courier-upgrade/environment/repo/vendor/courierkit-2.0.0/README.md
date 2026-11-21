# courierkit 2.0.0

Python SDK for the CourierKit messaging service (email and SMS).

```python
import courierkit

client = courierkit.Client.from_config({"api_key": "ck_live_..."})
msg = client.messages.create(channel="email", to="ada@example.com",
                             body="Your order has shipped", idempotency_key="evt_1001")
```

- `client.messages.create()` / `client.messages.create_batch()` (max 50 per batch)
- Errors: `CourierError`, `RateLimited`, `InvalidRecipient`
- CLI: `courierkit --version`, `courierkit register --project NAME [--config PATH]`

Upgrading from 1.x? Read `UPGRADING.md`.
