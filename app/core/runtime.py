"""Runtime switches for staged deployments; local behavior remains enabled by default."""
import os


def enabled(name: str, *, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    if value.lower() not in {"true", "false"}:
        raise ValueError(f"{name} must be true or false")
    return value.lower() == "true"


def production() -> bool:
    return os.getenv("APP_ENV", "development") == "production"
