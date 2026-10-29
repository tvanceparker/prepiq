"""Idempotent, additive repair for the approved TrafficData mapping gap.

Invoked only by ``scripts/audit_database.py --apply``. Existing values, columns,
tables and nullability are never rewritten. MySQL DDL commits implicitly.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncConnection

ADD_COLUMN = "ALTER TABLE `traffic_data` ADD COLUMN `traffic_count` INT NULL"


async def apply(connection: AsyncConnection) -> bool:
    schema = await connection.scalar(text("SELECT DATABASE()"))
    if not schema:
        raise ValueError("A database must be selected.")
    lock_name = "prepiq_0017_" + hashlib.sha256(schema.encode()).hexdigest()[:32]
    acquired = await connection.scalar(
        text("SELECT GET_LOCK(:name, 10)"), {"name": lock_name}
    )
    if acquired != 1:
        raise RuntimeError("Could not acquire the schema migration lock.")
    try:

        def needs_column(sync_connection):
            inspector = inspect(sync_connection)
            if not inspector.has_table("traffic_data"):
                raise ValueError(
                    "traffic_data must already exist; creating tables is not approved."
                )
            return "traffic_count" not in {
                column["name"] for column in inspector.get_columns("traffic_data")
            }

        if not await connection.run_sync(needs_column):
            return False
        await connection.execute(text(ADD_COLUMN))
        await connection.commit()
        return True
    finally:
        await connection.execute(
            text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name}
        )
