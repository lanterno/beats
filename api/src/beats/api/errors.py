"""Unified error envelope for the Beats API.

All HTTP errors emit a body of the shape::

    {
        "detail": "<human-readable message>",
        "code": "<MACHINE_READABLE_CODE>",
        "fields": [...],  # only on 422 validation failures
    }

The ``detail`` key keeps the historical FastAPI shape so existing clients
that read ``response.json().detail`` keep working. ``code`` is new and is
intended to be the canonical way new clients route errors. ``fields``,
when present, lists per-field validation problems with normalized paths.
"""

import logging
import math
import time
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

# Default machine-readable code for each common status. Routers may override
# by raising ``HTTPException(detail={"code": "PROJECT_NOT_ARCHIVED", "message": ...})``
# but the simple ``raise HTTPException(404, "Project not found")`` form
# auto-falls back to NOT_FOUND.
_DEFAULT_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    410: "GONE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    502: "UPSTREAM_ERROR",
    503: "SERVICE_UNAVAILABLE",
    504: "UPSTREAM_TIMEOUT",
}


def error_code(status_code: int, code: str | None = None) -> str:
    """The envelope's `code`: the one given, else the status default."""
    return code or _DEFAULT_CODES.get(status_code, f"HTTP_{status_code}")


def envelope(
    *,
    status_code: int,
    detail: str,
    code: str | None = None,
    fields: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Build a normalized error response."""
    body: dict[str, Any] = {
        "detail": detail,
        "code": error_code(status_code, code),
    }
    if fields is not None:
        body["fields"] = fields
    return JSONResponse(status_code=status_code, content=body)


async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Wrap raises of ``HTTPException`` into the standard envelope, the
    framework's own too: an address that isn't there, a method it doesn't take.

    The ``detail`` argument is normally a string. If a router raises with a
    dict (e.g. ``{"code": "FOO", "message": "..."}``) we honor those keys so
    routers can opt into custom machine-readable codes without subclassing
    HTTPException.
    """
    raw = exc.detail
    if isinstance(raw, dict):
        code = raw.get("code")
        detail = raw.get("message") or raw.get("detail") or str(raw)
        fields = raw.get("fields")
    else:
        code = None
        detail = str(raw) if raw is not None else ""
        fields = None
    response = envelope(
        status_code=exc.status_code,
        detail=detail,
        code=code,
        fields=fields,
    )
    # The `Allow` of a 405, which a client may go by.
    response.headers.update(exc.headers or {})
    return response


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """A request over one of slowapi's limits: 429 `RATE_LIMITED`, in the envelope.

    slowapi's own handler answers `{"error": "Rate limit exceeded: …"}`, which
    none of the clients parse. `Retry-After` is the whole seconds until the
    window of the limit that was hit resets, read from the limiter itself:
    slowapi records which limit that was, and under which key, on
    `request.state.view_rate_limit` before it raises.

    A refusal on one of the per-account write limits is also the one record
    kept of it: `WRITE_LIMIT_REFUSED` in the log, read by the control plane
    (docs/backoffice.md § *Abuse*) through the `write_limit_refusals`
    metric in `terraform/monitoring.tf`. Nothing is stored — a count of an
    account's refusals is behaviour, and the control plane keeps operational
    metadata rather than a history of what somebody did. The address-keyed
    doors are left out: they are refused by the hundred and already counted
    by `api_rejections`.
    """
    item, identifiers = request.state.view_rate_limit
    reset_at, _remaining = request.app.state.limiter.limiter.get_window_stats(item, *identifiers)
    retry_after = max(1, math.ceil(reset_at - time.time()))
    # `account_key` in `api/rate_limits.py` sets the flag on every request
    # to a route carrying one of the three per-account write limits, so this
    # needs neither the list of those routes nor that module — which reads
    # `beats.settings`, and this one is in the operator's composition root
    # (the isolation pin in `test_operator.py`).
    if getattr(request.state, "account_limited", False):
        logger.warning(
            "WRITE_LIMIT_REFUSED route=%s account=%s limit=%s",
            request.url.path,
            getattr(request.state, "user_id", "") or "-",
            exc.detail,
        )
    response = envelope(
        status_code=429,
        detail=f"Too many requests (the limit is {exc.detail}). "
        f"Try again in {retry_after} second{'' if retry_after == 1 else 's'}.",
        code="RATE_LIMITED",
    )
    response.headers["Retry-After"] = str(retry_after)
    return response


_PYDANTIC_MESSAGE_PREFIXES = ("Value error, ", "Assertion failed, ")


def _validator_message(msg: str) -> str:
    for prefix in _PYDANTIC_MESSAGE_PREFIXES:
        if msg.startswith(prefix):
            return msg[len(prefix) :]
    return msg


async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Convert pydantic / FastAPI validation errors into the envelope.

    Each field reports a ``path`` (dot-joined location, with the ``body``
    prefix stripped so paths feel natural to consumers), the human message,
    and the validation type. An empty ``path`` is the body as a whole: a
    route whose body is one bare object (``PUT /api/projects/{id}/contract``)
    reports that object's own model-level validators there, where the same
    object nested in a larger body would be named (``contract``).

    The message is the validator's own sentence. Pydantic prefixes what a
    ``ValueError`` raised in a validator says with its kind — "Value error,
    a contract needs at least one term" — and clients show the message as
    is, beside the input or in a toast, so the prefix comes off here.
    """
    fields: list[dict[str, Any]] = []
    for err in exc.errors():
        loc = [p for p in err.get("loc", []) if p not in ("body", "query", "path")]
        fields.append(
            {
                "path": ".".join(str(p) for p in loc),
                "message": _validator_message(err.get("msg", "")),
                "type": err.get("type", ""),
            }
        )
    summary = (
        "Validation failed for one field"
        if len(fields) == 1
        else f"Validation failed for {len(fields)} fields"
    )
    return envelope(
        status_code=422,
        detail=summary,
        code="VALIDATION_ERROR",
        fields=fields,
    )
