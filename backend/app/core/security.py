"""Optional API-key security dependency (disabled by default for local dev)."""

from __future__ import annotations

import secrets

from fastapi import Request

from .errors import UnauthorizedError


async def require_api_key(request: Request) -> None:
    settings = request.app.state.settings
    if not settings.api_key_enabled:
        return
    provided = request.headers.get("X-API-Key", "")
    expected = settings.api_key.get_secret_value()
    if not expected or not secrets.compare_digest(provided, expected):
        raise UnauthorizedError()
