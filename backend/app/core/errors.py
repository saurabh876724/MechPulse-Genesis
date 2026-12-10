"""Application error hierarchy and opaque HTTP mapping."""

from __future__ import annotations


class MechPulseError(Exception):
    """Base class for API-visible errors."""

    status_code = 500
    error_code = "internal_error"
    public_message = "An unexpected error occurred."

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.public_message)
        self.detail = detail


class BadRequestError(MechPulseError):
    status_code = 400
    error_code = "bad_request"
    public_message = "The request could not be processed."


class UploadTooLargeError(BadRequestError):
    error_code = "upload_too_large"
    public_message = "The uploaded file exceeds the configured size limit."


class ResourceNotFoundError(MechPulseError):
    status_code = 404
    error_code = "not_found"
    public_message = "The requested resource was not found."


class ConflictError(MechPulseError):
    status_code = 409
    error_code = "conflict"
    public_message = "The request conflicts with the current state."


class ServiceUnavailableError(MechPulseError):
    status_code = 503
    error_code = "service_unavailable"
    public_message = "A required service or model artifact is unavailable."


class UnauthorizedError(MechPulseError):
    status_code = 401
    error_code = "unauthorized"
    public_message = "A valid API key is required."
