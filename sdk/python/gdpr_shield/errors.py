"""Exceptions raised by the client.

No exception message, attribute or repr contains request text, response text or the API key. Catch
`GDPRShieldError` and stop the operation: a failed privacy call means the text has not been cleared.
"""

from __future__ import annotations


class GDPRShieldError(Exception):
    """Base class. `code` is a fixed identifier from the server or the client."""

    def __init__(self, code: str, *, status: int | None = None, request_id: str | None = None) -> None:
        self.code = code
        self.status = status
        self.request_id = request_id
        parts = [code]
        if status is not None:
            parts.append(f"status={status}")
        if request_id is not None:
            parts.append(f"request_id={request_id}")
        super().__init__(" ".join(parts))


class ConfigurationError(GDPRShieldError):
    """The client was set up in a way that is missing or unsafe."""


class APIError(GDPRShieldError):
    """The server answered with an error not covered by a subclass (for example 404 or 500)."""


class AuthenticationError(APIError):
    """401 or 403: key missing or wrong, an admin key on a client route, or a policy the key may not select."""


class ValidationError(APIError):
    """The request was refused as invalid. `fields` holds field paths, never values."""

    def __init__(self, code: str, *, status: int | None = None, request_id: str | None = None,
                 fields: tuple[str, ...] = ()) -> None:
        super().__init__(code, status=status, request_id=request_id)
        self.fields = fields


class RateLimitError(APIError):
    """429. Wait `retry_after` seconds before sending again."""

    def __init__(self, code: str, *, status: int | None = None, request_id: str | None = None,
                 retry_after: float | None = None) -> None:
        super().__init__(code, status=status, request_id=request_id)
        self.retry_after = retry_after


class ServiceUnavailableError(APIError):
    """502, 503 or 504: the server, its detector, audit store or provider could not complete the request."""


class BlockedByPolicyError(GDPRShieldError):
    """The policy decision is block. Do not forward or store the original text."""

    def __init__(self, code: str = "blocked_by_policy", *, status: int | None = None,
                 request_id: str | None = None, entity_counts: dict[str, int] | None = None) -> None:
        super().__init__(code, status=status, request_id=request_id)
        self.entity_counts = dict(entity_counts or {})


class TransportError(GDPRShieldError):
    """No usable HTTP exchange happened (connection refused, TLS failure, broken connection)."""


class RequestTimeoutError(TransportError):
    """The request timed out. The server may or may not have processed it."""


class ResponseError(GDPRShieldError):
    """The server's success response did not have the expected shape."""
