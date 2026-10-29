"""Allow the optional legacy employee login code without changing its live type.

Only the existing integer column's NOT NULL token changes. Its type, default,
comment, position and indexes are retained. No row values are rewritten.
"""

from __future__ import annotations

import hashlib
import re
from sqlalchemy import Integer, inspect, text
from sqlalchemy.ext.asyncio import AsyncConnection


def nullable_definition(create_table: str) -> str:
    """Retain the server's complete column declaration, changing one null token."""
    for line in create_table.splitlines():
        declaration = line.strip().removesuffix(",")
        if not declaration.startswith("`login_code`"):
            continue
        match = re.fullmatch(
            r"(`login_code`\s+(?:tinyint|smallint|mediumint|int|integer|bigint)"
            r"(?:\(\d+\))?(?:\s+(?:unsigned|zerofill))*)\s+NOT\s+NULL(.*)",
            declaration,
            re.IGNORECASE,
        )
        if not match or "auto_increment" in match.group(2).lower():
            raise ValueError(
                "Unsupported login_code declaration; manual review required."
            )
        return match.group(1) + " NULL" + match.group(2)
    raise ValueError("The live login_code declaration could not be found.")


async def apply(connection: AsyncConnection) -> bool:
    schema = await connection.scalar(text("SELECT DATABASE()"))
    if not schema:
        raise ValueError("A database must be selected.")
    lock_name = "prepiq_0018_" + hashlib.sha256(schema.encode()).hexdigest()[:32]
    if (
        await connection.scalar(text("SELECT GET_LOCK(:name, 10)"), {"name": lock_name})
        != 1
    ):
        raise RuntimeError("Could not acquire the schema migration lock.")
    try:

        def get_column(sync_connection):
            inspector = inspect(sync_connection)
            if not inspector.has_table("employees"):
                raise ValueError(
                    "employees must already exist; creating tables is not approved."
                )
            return next(
                (
                    column
                    for column in inspector.get_columns("employees")
                    if column["name"] == "login_code"
                ),
                None,
            )

        column = await connection.run_sync(get_column)
        if (
            column is None
            or not isinstance(column["type"], Integer)
            or column.get("computed")
        ):
            raise ValueError("An existing integer login_code column is required.")
        if column["nullable"]:
            return False
        row = (await connection.execute(text("SHOW CREATE TABLE `employees`"))).first()
        declaration = nullable_definition(row[1])
        await connection.execute(
            text("ALTER TABLE `employees` MODIFY COLUMN " + declaration)
        )
        await connection.commit()
        return True
    finally:
        await connection.execute(
            text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name}
        )
