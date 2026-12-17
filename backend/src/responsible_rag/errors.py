"""Domain errors shared by every layer; the API maps them onto HTTP responses."""


class AppError(Exception):
    """Base application error carrying an HTTP status code.

    ``code`` is an optional machine-readable identifier (e.g.
    ``"verification_expired"``) that clients can branch on; it is only
    included in the response body when set.
    """

    status_code: int = 500
    detail: str = "Internal server error"
    code: str | None = None

    def __init__(self, detail: str | None = None, *, code: str | None = None) -> None:
        self.detail = detail or self.detail
        self.code = code or self.code
        super().__init__(self.detail)


class ValidationError(AppError):
    status_code = 400
    detail = "Invalid request"


class NotFoundError(AppError):
    status_code = 404
    detail = "Resource not found"


class ForbiddenError(AppError):
    status_code = 403
    detail = "Forbidden"


class UnauthorizedError(AppError):
    status_code = 401
    detail = "Not authenticated"


class ConflictError(AppError):
    status_code = 409
    detail = "Resource already exists"


class TooManyRequestsError(AppError):
    status_code = 429
    detail = "Too many requests"


class DatabaseUnavailableError(AppError):
    status_code = 503
    detail = "Database not available"
