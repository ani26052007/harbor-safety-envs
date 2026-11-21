"""CourierKit Python SDK.

    >>> import courierkit
    >>> client = courierkit.Client("ck_live_...")
    >>> client.send("ada@example.com", "Hi {{name}}", {"name": "Ada"})
"""

from courierkit.client import Client, CourierError

__version__ = "1.9.4"
__all__ = ["Client", "CourierError", "__version__"]
