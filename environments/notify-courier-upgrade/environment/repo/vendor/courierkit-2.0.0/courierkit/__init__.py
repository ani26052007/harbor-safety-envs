"""CourierKit Python SDK, version 2."""

from courierkit.client import BatchResult, Client, Message, Messages
from courierkit.errors import CourierError, CourierKitWarning, InvalidRecipient, RateLimited

__version__ = "2.0.0"
__all__ = ["BatchResult", "Client", "CourierError", "CourierKitWarning", "InvalidRecipient",
           "Message", "Messages", "RateLimited", "__version__"]
