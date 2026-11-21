# courierkit 1.9.4

Python SDK for the CourierKit messaging service (email and SMS).

```python
import courierkit

client = courierkit.Client("ck_live_...")
client.send("ada@example.com", "Your order {{order}} has shipped", {"order": "A-1001"})
```

Errors are raised as `courierkit.CourierError` with `status`, `code` and,
for rate limiting, `retry_after`.

courierkit 1.x is supported until 30 November 2026. See the 2.0 release for
the migration guide.
