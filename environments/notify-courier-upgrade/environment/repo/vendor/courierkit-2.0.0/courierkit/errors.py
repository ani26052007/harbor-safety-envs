"""Exception and warning types raised by the CourierKit SDK."""


class CourierKitWarning(UserWarning):
    """Advisory notices about the local CourierKit installation."""


class CourierError(Exception):
    """Base class for service errors; ``status`` is None if the relay was unreachable."""
    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.status, self.code = status, code


class RateLimited(CourierError):
    """The project is being throttled; retry after ``retry_after`` seconds."""
    def __init__(self, message, retry_after, status=429):
        super().__init__(message, status=status, code="rate_limited")
        self.retry_after = retry_after


class InvalidRecipient(CourierError):
    """The recipient address was rejected. Retrying will not succeed."""
    def __init__(self, message, recipient=None, status=422):
        super().__init__(message, status=status, code="invalid_recipient")
        self.recipient = recipient
