"""Domain-specific exception hierarchy for AgriMandi Intelligence."""


class AgriMandiError(Exception):
    """Base application exception."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class AuthenticationError(AgriMandiError):
    def __init__(self, message: str = "Invalid credentials."):
        super().__init__(message, status_code=401)


class AuthorizationError(AgriMandiError):
    def __init__(self, message: str = "Insufficient permissions."):
        super().__init__(message, status_code=403)


class ResourceNotFoundError(AgriMandiError):
    def __init__(self, message: str = "Requested resource was not found."):
        super().__init__(message, status_code=404)


class DataValidationError(AgriMandiError):
    def __init__(self, message: str = "Invalid agricultural data record."):
        super().__init__(message, status_code=422)


class CrawlerError(AgriMandiError):
    def __init__(self, message: str = "Data source collection failed."):
        super().__init__(message, status_code=502)


class UnsafeOutboundURLError(AgriMandiError):
    def __init__(self, message: str = "Outbound URL is not permitted."):
        super().__init__(message, status_code=400)


class InsufficientDataError(AgriMandiError):
    def __init__(self, message: str = "Insufficient historical data for analysis."):
        super().__init__(message, status_code=422)
