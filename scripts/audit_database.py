"""Compare live MySQL columns with current ORM mappings; audit is read-only by default.

Run from the repository root with .venv/bin/python scripts/audit_database.py.
Only --apply can run the narrowly approved, idempotent 0017/0018 repairs.
No historical migration chain, row queries, table creation or destructive DDL is run.
"""

from __future__ import annotations

import argparse
import asyncio
from importlib import import_module
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import Boolean, Integer, MetaData, String, inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

ROOT = Path(__file__).resolve().parents[1]
APPROVED_REPAIRS = (
    ("scripts.migrations.0017_add_traffic_count", "traffic_data", "traffic_count"),
    (
        "scripts.migrations.0018_allow_nullable_employee_login_code",
        "employees",
        "login_code",
    ),
)


def database_url(env_file: Path) -> URL:
    """Use dotenv without printing a DSN, credentials, host or configuration values."""
    load_dotenv(env_file)
    required = ("DB_HOST", "DB_USER", "DB_NAME", "DB_PASSWORD")
    if any(name not in os.environ for name in required):
        raise ValueError("Database configuration is incomplete.")
    return URL.create(
        "mysql+aiomysql",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "3306")),
        database=os.environ["DB_NAME"],
    )


def mapped_metadata() -> MetaData:
    """Load the same model registry as the app, without app startup or schedulers."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import_module("app.db.models")
    return import_module("app.db.session").Base.metadata


def type_signature(column_type: Any) -> str:
    """Ignore MySQL integer display widths and normalize its Boolean spelling.

    Enum labels, numeric precision/scale, text families, string lengths, integer
    widths and signedness remain meaningful differences. This is not an index,
    default, foreign-key, collation or data-quality audit.
    """
    if isinstance(column_type, Boolean):
        return "TINYINT(1)"
    if type(column_type) is String and column_type.length is None:
        return "VARCHAR(*)"
    compiled = str(column_type.compile(dialect=mysql.dialect())).upper()
    compiled = re.sub(r"\bINTEGER\b", "INT", compiled)
    compiled = re.sub(r"\bNUMERIC\b", "DECIMAL", compiled)
    compiled = re.sub(r"\bCHARACTER SET\s+\w+|\bCOLLATE\s+\w+", "", compiled)
    # ENUM values are case-sensitive contract strings; preserve their spelling.
    if (
        isinstance(column_type, mysql.ENUM)
        or getattr(column_type, "enums", None) is not None
    ):
        return "ENUM" + json.dumps(list(column_type.enums), ensure_ascii=True)
    compiled = re.sub(r"\b(INT|BIGINT|SMALLINT|MEDIUMINT)\(\d+\)", r"\1", compiled)
    return re.sub(r"\s+", "", compiled)


async def schema_snapshot(
    connection: AsyncConnection,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Reflect schema metadata only. Never select from an application table."""

    def reflect(sync_connection):
        inspector = inspect(sync_connection)
        return {
            table: {
                column["name"]: {"type": column["type"], "nullable": column["nullable"]}
                for column in inspector.get_columns(table)
            }
            for table in inspector.get_table_names()
        }

    return await connection.run_sync(reflect)


def compare_schema(
    metadata: MetaData, actual: dict[str, dict[str, dict[str, Any]]]
) -> dict[str, Any]:
    expected_tables = set(metadata.tables)
    missing_tables = sorted(expected_tables - actual.keys())
    missing_columns = []
    type_mismatches = []
    nullability_mismatches = []
    extra_columns = []
    for table_name in sorted(expected_tables & actual.keys()):
        table = metadata.tables[table_name]
        live = actual[table_name]
        for column in table.columns:
            expected_type = type_signature(column.type)
            identity = {"table": table_name, "column": column.name}
            if column.name not in live:
                missing_columns.append(
                    {
                        **identity,
                        "expected_type": expected_type,
                        "expected_nullable": column.nullable,
                    }
                )
                continue
            reflected = live[column.name]
            actual_type = type_signature(reflected["type"])
            matches = expected_type == actual_type or (
                expected_type == "VARCHAR(*)"
                and re.fullmatch(r"VARCHAR(?:\(\d+\))?", actual_type)
            )
            if not matches:
                type_mismatches.append(
                    {**identity, "expected": expected_type, "actual": actual_type}
                )
            if bool(column.nullable) != bool(reflected["nullable"]):
                nullability_mismatches.append(
                    {
                        **identity,
                        "expected_nullable": column.nullable,
                        "actual_nullable": bool(reflected["nullable"]),
                    }
                )
        extra_columns.extend(
            {"table": table_name, "column": name}
            for name in sorted(live.keys() - set(table.columns.keys()))
        )
    return {
        "mapped_table_count": len(expected_tables),
        "live_table_count": len(actual),
        "missing_tables": missing_tables,
        "missing_columns": missing_columns,
        "type_mismatches": type_mismatches,
        "nullability_mismatches": nullability_mismatches,
        "unmapped_tables": sorted(actual.keys() - expected_tables),
        "extra_columns": extra_columns,
        "has_contract_drift": bool(
            missing_tables
            or missing_columns
            or type_mismatches
            or nullability_mismatches
        ),
    }


async def audit(
    connection: AsyncConnection, metadata: MetaData, *, apply: bool = False
) -> dict[str, Any]:
    report = compare_schema(metadata, await schema_snapshot(connection))
    report["mode"] = "apply" if apply else "audit"
    report["applied_repairs"] = []
    # Validate every allowlisted mapping before any DDL. Never generate an ALTER
    # from a general diff; all other nullability/type differences remain manual.
    if apply:
        for module_name, table_name, column_name in APPROVED_REPAIRS:
            table = metadata.tables.get(table_name)
            column = table.columns.get(column_name) if table is not None else None
            if (
                column is None
                or not isinstance(column.type, Integer)
                or not column.nullable
            ):
                raise ValueError(
                    "Approved migration does not match the current mappings."
                )
            if table_name == "traffic_data" and type_signature(column.type) != "INT":
                raise ValueError(
                    "Approved migration does not match the current mappings."
                )
        applied = []
        for module_name, _, _ in APPROVED_REPAIRS:
            if await import_module(module_name).apply(connection):
                applied.append(module_name.rsplit(".", 1)[-1])
        if applied:
            report = {
                **compare_schema(metadata, await schema_snapshot(connection)),
                "mode": "apply",
                "applied_repairs": applied,
            }
    report["summary"] = {
        key: len(report[key])
        for key in (
            "missing_tables",
            "missing_columns",
            "type_mismatches",
            "nullability_mismatches",
            "unmapped_tables",
            "extra_columns",
        )
    }
    report["scope"] = (
        "Mapped table/column presence, column types and nullability; no indexes, constraints, defaults, collations or row data."
    )
    return report


def write_snapshot(path: Path, snapshot: dict[str, dict[str, dict[str, Any]]]) -> None:
    """Capture types/nullability, never row data, defaults or connection values."""
    serialized = {
        table: {
            name: {
                "type": type_signature(column["type"]),
                "nullable": bool(column["nullable"]),
            }
            for name, column in sorted(columns.items())
        }
        for table, columns in sorted(snapshot.items())
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as output:
        json.dump(
            {
                "scope": "Column metadata only; not a restorable database backup.",
                "tables": serialized,
            },
            output,
            indent=2,
            sort_keys=True,
        )
        output.write("\n")


async def run(args: argparse.Namespace) -> dict[str, Any]:
    url = database_url(args.env_file)
    metadata = mapped_metadata()
    engine = create_async_engine(
        url, echo=False, hide_parameters=True, connect_args={"connect_timeout": 10}
    )
    try:
        async with engine.connect() as connection:
            if args.snapshot:
                write_snapshot(args.snapshot, await schema_snapshot(connection))
            report = await audit(connection, metadata, apply=args.apply)
            if args.snapshot:
                report["before_snapshot"] = str(args.snapshot)
            return report
    finally:
        await engine.dispose()
        # Loading the ORM registry constructs the app engine but never connects it.
        session_module = sys.modules.get("app.db.session")
        if session_module is not None:
            await session_module.async_engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_env = (
        ROOT / "local.env" if (ROOT / "local.env").is_file() else ROOT / ".env"
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=default_env,
        help="Dotenv file; existing environment variables take precedence",
    )
    parser.add_argument(
        "--snapshot",
        type=Path,
        help="Write column metadata before any repair; refuses to overwrite an existing file",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply only approved 0017 traffic_count and 0018 optional login_code repairs; report all other drift",
    )
    args = parser.parse_args(argv)
    try:
        report = asyncio.run(run(args))
    except Exception as error:
        # Driver/SQLAlchemy exception text can contain connection details. Keep it private.
        print(
            json.dumps(
                {
                    "status": "error",
                    "error_type": type(error).__name__,
                    "message": "Database audit failed. Check local configuration, connection permissions and schema access; no exception or connection values are printed.",
                }
            )
        )
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 2 if report["has_contract_drift"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
