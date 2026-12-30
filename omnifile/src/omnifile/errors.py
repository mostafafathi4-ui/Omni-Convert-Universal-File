"""Error taxonomy for OmniFile Engine.

Every error has a stable code, a user message, a retryable flag and optional
details. The CLI maps each error class to a process exit code.
"""

from __future__ import annotations

from typing import Any


class OmniFileError(Exception):
    """Base class for all expected OmniFile errors."""

    code: str = "OMNIFILE_ERROR"
    retryable: bool = False
    exit_code: int = 4

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        retryable: bool | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details or {}
        if retryable is not None:
            self.retryable = retryable
        if code is not None:
            self.code = code

    def to_error_info(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "details": self.details,
        }


class UsageError(OmniFileError):
    code = "USAGE_ERROR"
    exit_code = 2


class ConfigError(UsageError):
    code = "CONFIG_ERROR"


class UnsupportedFormatError(OmniFileError):
    code = "UNSUPPORTED_FORMAT"
    exit_code = 3


class UnsupportedRouteError(OmniFileError):
    code = "UNSUPPORTED_ROUTE"
    exit_code = 3


class ToolMissingError(OmniFileError):
    code = "TOOL_MISSING"
    exit_code = 3


class ConversionFailedError(OmniFileError):
    code = "CONVERSION_FAILED"
    exit_code = 4


class InvalidInputError(OmniFileError):
    code = "INVALID_INPUT"
    exit_code = 4


class ToolFailedError(OmniFileError):
    code = "TOOL_FAILED"
    exit_code = 4
    retryable = True


class ToolTimeoutError(OmniFileError):
    code = "TIMEOUT"
    exit_code = 4
    retryable = True


class CancelledError(OmniFileError):
    code = "CANCELLED"
    exit_code = 7


class InterruptedError(OmniFileError):
    code = "INTERRUPTED"
    exit_code = 8
    retryable = True


class ValidationFailedError(OmniFileError):
    code = "VALIDATION_FAILED"
    exit_code = 5


class OutputExistsError(OmniFileError):
    code = "OUTPUT_EXISTS"
    exit_code = 6


class OutputLockedError(OmniFileError):
    code = "OUTPUT_LOCKED"
    exit_code = 4


class OutputAccessDeniedError(OmniFileError):
    code = "OUTPUT_ACCESS_DENIED"
    exit_code = 4


class DiskFullError(OmniFileError):
    code = "DISK_FULL"
    exit_code = 4


class PathTooLongError(OmniFileError):
    code = "PATH_TOO_LONG"
    exit_code = 4


class SecurityError(OmniFileError):
    code = "SECURITY_VIOLATION"
    exit_code = 6


class InputChangedError(OmniFileError):
    code = "INPUT_CHANGED"
    exit_code = 4


class ConfigChangedError(OmniFileError):
    code = "CONFIG_CHANGED"
    exit_code = 4


class ProtectedFileError(OmniFileError):
    code = "PROTECTED_FILE"
    exit_code = 3
