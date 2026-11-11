"""Base outcome contracts for application layer workflows."""

from dataclasses import dataclass


@dataclass(kw_only=True)
class BaseResult:
    """Base outcome object returned by all application action functions."""

    success: bool = True
    error_message: str | None = None

    @classmethod
    def fail(cls, message: str) -> BaseResult:
        """Convenience factory for failed results."""
        return cls(success=False, error_message=message)
