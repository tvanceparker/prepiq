"""Best-effort activity recording isolated from the caller's business transaction."""

import json
from app.core.logging import logger


def _activity_value(value):
    if hasattr(value, "__table__"):
        return {
            column.name: getattr(value, column.name)
            for column in value.__table__.columns
        }
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


async def record_activity(repository, action, details=None, *, plain_text=False):
    try:
        try:
            serialized = (
                ("" if details is None else str(details))
                if plain_text
                else (
                    ""
                    if details is None
                    else json.dumps(details, default=_activity_value, indent=2)
                )
            )
        except (TypeError, ValueError):
            serialized = str(details)
        async with repository.db.begin_nested():
            await repository.create({"action": action, "details": serialized})
    except Exception:
        logger.exception("Failed to log activity '%s'", action)
