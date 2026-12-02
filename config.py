"""Runtime configuration helpers for Lyrax."""
import os


def _parse_boolean(value: str | None) -> bool:
    if not isinstance(value, str):
        return False

    return value.strip().lower() in {"1", "true", "yes"}


def current_environment() -> str:
    """Return the configured Lyrax environment name."""

    return os.getenv("LYRAX_ENV", "production").strip().lower()


def is_development_environment() -> bool:
    """Indicate whether Lyrax is running in development mode."""

    return current_environment() == "development"


def allow_loopback_testing() -> bool:
    """Return True when loopback testing is explicitly enabled in dev."""

    if not is_development_environment():
        return False

    return _parse_boolean(os.getenv("LYRAX_DEV_ALLOW_LOOPBACK", "false"))
