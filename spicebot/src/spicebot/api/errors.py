"""Error taxonomy for calls to the game server.

The class of an error tells the caller what is known about the outcome and whether a retry is
safe. The important distinction for writes that change money is between "definitely not
executed" and "may have been executed" (:class:`UncertainOutcome`).
"""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """Base class. ``executed`` is ``False`` when the server certainly did not apply the request,
    and ``None`` when that is unknown."""

    executed: bool | None = False

    def __init__(
        self,
        message: str,
        *,
        route: str = "",
        status: int | None = None,
        code: str | None = None,
        body: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.route = route
        self.status = status
        self.code = code
        self.body = body

    def __str__(self) -> str:
        bits = [self.route or "request"]
        if self.status is not None:
            bits.append(f"HTTP {self.status}")
        if self.code:
            bits.append(self.code)
        return f"{' '.join(bits)}: {self.message}"


class DeadlineExceeded(ApiError):
    """Refused locally: there was not enough time left to send the request. Nothing was sent."""


class CircuitOpen(ApiError):
    """Refused locally: the circuit breaker is open after repeated infrastructure failures."""

    def __init__(self, message: str, *, route: str = "", retry_in_s: float = 0.0) -> None:
        super().__init__(message, route=route)
        self.retry_in_s = retry_in_s


class TransportError(ApiError):
    """The request could not be completed at the network level."""

    def __init__(self, message: str, *, route: str = "", sent: bool | None) -> None:
        super().__init__(message, route=route)
        #: ``False`` = never left this machine; ``None`` = may have reached the server.
        self.sent = sent
        self.executed = False if sent is False else None


class UncertainOutcome(ApiError):
    """A non-idempotent write whose effect is unknown. Never retry blindly: reconcile first."""

    executed = None


class AuthError(ApiError):
    """401: the key is missing, malformed or unknown. Retrying burns the shared failed-auth budget."""


class Forbidden(ApiError):
    """403: authenticated but not allowed (not a participant, classified, hidden data)."""


class NotFound(ApiError):
    """404: for example a store outside the selected map."""


class Rejected(ApiError):
    """400: the request was understood and refused (validation or a game rule). Not executed."""


class Conflict(ApiError):
    """409: wrong phase, expired round, already leading, game reset... Not executed."""


class RateLimited(ApiError):
    """429: a budget is exhausted. Not executed. ``retry_after_s`` is the server's hint."""

    def __init__(
        self,
        message: str,
        *,
        route: str = "",
        status: int = 429,
        code: str | None = None,
        body: Any = None,
        retry_after_s: float = 1.0,
        budget: str | None = None,
    ) -> None:
        super().__init__(message, route=route, status=status, code=code, body=body)
        self.retry_after_s = retry_after_s
        self.budget = budget


class PayloadTooLarge(ApiError):
    """413: JSON body above the server's size limit."""


class ServerError(ApiError):
    """5xx. For reads this is retryable; for unsafe writes the client raises UncertainOutcome instead."""

    executed = None


class SchemaError(Exception):
    """A response or event did not have the shape the API contract promises."""

    def __init__(self, what: str, detail: str) -> None:
        super().__init__(f"{what}: {detail}")
        self.what = what
        self.detail = detail
