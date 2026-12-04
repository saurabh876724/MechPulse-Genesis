"""Centralized exception handlers returning opaque messages with a request id."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import MechPulseError, UnauthorizedError

logger = logging.getLogger("mechpulse")


def request_id_of(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid.uuid4()))


def _error_response(request: Request, status_code: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": error, "message": message, "request_id": request_id_of(request)},
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(MechPulseError)
    async def handle_domain_error(request: Request, error: MechPulseError) -> JSONResponse:
        logger.warning("domain_error", extra={"request_id": request_id_of(request), "status_code": error.status_code})
        headers = {"WWW-Authenticate": "X-API-Key"} if isinstance(error, UnauthorizedError) else None
        response = _error_response(request, error.status_code, error.error_code, error.public_message)
        if headers:
            response.headers.update(headers)
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        details = "; ".join(
            f"{'.'.join(str(part) for part in item.get('loc', ()))}: {item.get('msg', 'invalid')}"
            for item in error.errors()
        )
        return _error_response(request, 422, "validation_error", f"Invalid request: {details}"[:500])

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        return _error_response(request, error.status_code, "http_error", str(error.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
        logger.exception("unhandled_error", extra={"request_id": request_id_of(request)})
        return _error_response(request, 500, "internal_error", "An unexpected error occurred.")
