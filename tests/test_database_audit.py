"""Schema tooling contracts use metadata and fake connections, never a live DB."""

from importlib import import_module
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import (
    Boolean,
    Column,
    Enum,
    Integer,
    JSON,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
)
from sqlalchemy.dialects import mysql

from scripts import audit_database as audit

migration = import_module("scripts.migrations.0017_add_traffic_count")


def metadata():
    result = MetaData()
    Table(
        "traffic_data",
        result,
        Column("traffic_id", Integer, primary_key=True),
        Column("traffic_count", Integer, nullable=True),
    )
    Table("employees", result, Column("login_code", Integer, nullable=True))
    return result


def traffic_snapshot(*, present=True):
    columns = {
        "traffic_id": {"type": mysql.INTEGER(display_width=11), "nullable": False}
    }
    if present:
        columns["traffic_count"] = {"type": mysql.INTEGER(), "nullable": True}
    return {
        "traffic_data": columns,
        "employees": {"login_code": {"type": mysql.INTEGER(), "nullable": True}},
    }


def test_type_comparison_handles_mysql_spelling_without_hiding_physical_drift():
    assert audit.type_signature(Boolean()) == audit.type_signature(
        mysql.TINYINT(display_width=1)
    )
    assert audit.type_signature(Integer()) == audit.type_signature(
        mysql.INTEGER(display_width=11)
    )
    assert audit.type_signature(mysql.LONGTEXT()) == "LONGTEXT"
    assert audit.type_signature(
        mysql.VARCHAR(100, charset="utf8mb4", collation="utf8mb4_bin")
    ) == audit.type_signature(String(100))
    assert audit.type_signature(JSON()) == "JSON"
    assert audit.type_signature(Numeric(16, 6)) != audit.type_signature(Numeric(10, 2))
    assert audit.type_signature(mysql.INTEGER(unsigned=True)) != audit.type_signature(
        Integer()
    )
    assert audit.type_signature(Enum("Basic", "Full")) != audit.type_signature(
        Enum("basic", "full")
    )


def test_reports_exact_missing_columns_types_nullability_and_preserves_extra_history():
    expected = metadata()
    Table("missing_table", expected, Column("id", Integer, primary_key=True))
    Table(
        "employees",
        expected,
        Column("login_code", Integer, nullable=True),
        Column("name", String(100), nullable=False),
        extend_existing=True,
    )
    actual = {
        **traffic_snapshot(present=False),
        "employees": {
            "login_code": {"type": mysql.BIGINT(), "nullable": False},
            "name": {"type": mysql.VARCHAR(255), "nullable": False},
            "legacy": {"type": String(10), "nullable": True},
        },
        "historical_table": {},
    }
    result = audit.compare_schema(expected, actual)
    assert result["mapped_table_count"] == 3
    assert result["missing_tables"] == ["missing_table"]
    assert result["missing_columns"] == [
        {
            "table": "traffic_data",
            "column": "traffic_count",
            "expected_type": "INT",
            "expected_nullable": True,
        }
    ]
    assert result["nullability_mismatches"] == [
        {
            "table": "employees",
            "column": "login_code",
            "expected_nullable": True,
            "actual_nullable": False,
        }
    ]
    assert {item["column"] for item in result["type_mismatches"]} == {
        "login_code",
        "name",
    }
    assert result["unmapped_tables"] == ["historical_table"]
    assert result["extra_columns"] == [{"table": "employees", "column": "legacy"}]
    assert actual["employees"]["login_code"]["nullable"] is False


def test_unspecified_varchar_length_does_not_crash_or_mislabel_text_and_json():
    expected = MetaData()
    Table(
        "values",
        expected,
        Column("label", String()),
        Column("notes", String()),
        Column("payload", JSON()),
    )
    result = audit.compare_schema(
        expected,
        {
            "values": {
                "label": {"type": mysql.VARCHAR(30), "nullable": True},
                "notes": {"type": Text(), "nullable": True},
                "payload": {"type": mysql.LONGTEXT(), "nullable": True},
            }
        },
    )
    assert {item["column"] for item in result["type_mismatches"]} == {
        "notes",
        "payload",
    }
    assert not any(item["column"] == "label" for item in result["type_mismatches"])


@pytest.mark.asyncio
async def test_default_audit_never_imports_or_executes_a_repair(monkeypatch):
    monkeypatch.setattr(
        audit,
        "schema_snapshot",
        AsyncMock(return_value=traffic_snapshot(present=False)),
    )
    monkeypatch.setattr(
        audit,
        "import_module",
        lambda _: pytest.fail("Read-only audit must not load a migration"),
    )
    connection = SimpleNamespace(execute=AsyncMock())
    result = await audit.audit(connection, metadata())
    assert result["mode"] == "audit" and result["applied_repairs"] == []
    connection.execute.assert_not_called()


@pytest.mark.asyncio
async def test_apply_is_one_explicit_allowlist_and_rechecks_the_result(monkeypatch):
    snapshot = AsyncMock(
        side_effect=[traffic_snapshot(present=False), traffic_snapshot()]
    )
    apply = AsyncMock(return_value=True)
    other = AsyncMock(return_value=False)
    imports = []
    monkeypatch.setattr(audit, "schema_snapshot", snapshot)
    monkeypatch.setattr(
        audit,
        "import_module",
        lambda name: imports.append(name)
        or SimpleNamespace(apply=apply if "0017" in name else other),
    )
    connection = object()
    result = await audit.audit(connection, metadata(), apply=True)
    assert imports == [
        "scripts.migrations.0017_add_traffic_count",
        "scripts.migrations.0018_allow_nullable_employee_login_code",
    ]
    apply.assert_awaited_once_with(connection)
    assert result["applied_repairs"] == ["0017_add_traffic_count"]
    assert result["has_contract_drift"] is False


@pytest.mark.asyncio
async def test_apply_refuses_to_reinterpret_the_approved_column_contract(monkeypatch):
    altered = MetaData()
    Table("traffic_data", altered, Column("traffic_count", String(20)))
    apply = AsyncMock()
    monkeypatch.setattr(
        audit,
        "schema_snapshot",
        AsyncMock(return_value=traffic_snapshot(present=False)),
    )
    monkeypatch.setattr(audit, "import_module", lambda _: SimpleNamespace(apply=apply))
    with pytest.raises(ValueError, match="current mappings"):
        await audit.audit(object(), altered, apply=True)
    apply.assert_not_awaited()


class Connection:
    def __init__(self, *, exists=True, present=False, acquired=1):
        self.exists = exists
        self.present = present
        self.acquired = acquired
        self.executed = []
        self.commits = 0

    async def scalar(self, statement, params=None):
        if "DATABASE()" in str(statement):
            return "schema_test"
        return self.acquired

    async def run_sync(self, callback):
        return callback(self)

    async def execute(self, statement, params=None):
        self.executed.append(str(statement))
        if str(statement) == migration.ADD_COLUMN:
            self.present = True

    async def commit(self):
        self.commits += 1

    def has_table(self, name):
        assert name == "traffic_data"
        return self.exists

    def get_columns(self, name):
        assert name == "traffic_data"
        return [{"name": "traffic_count"}] if self.present else []


@pytest.mark.asyncio
async def test_0017_is_idempotent_and_only_adds_one_nullable_column(monkeypatch):
    monkeypatch.setattr(migration, "inspect", lambda connection: connection)
    connection = Connection()
    assert await migration.apply(connection) is True
    assert await migration.apply(connection) is False
    assert (
        connection.executed.count(
            "ALTER TABLE `traffic_data` ADD COLUMN `traffic_count` INT NULL"
        )
        == 1
    )
    assert connection.commits == 1
    assert sum("RELEASE_LOCK" in statement for statement in connection.executed) == 2
    assert not any(
        "MODIFY" in statement
        or "DROP" in statement
        or "UPDATE" in statement
        or "INSERT" in statement
        for statement in connection.executed
    )


@pytest.mark.asyncio
async def test_0017_does_not_create_missing_tables_or_run_without_its_lock(monkeypatch):
    monkeypatch.setattr(migration, "inspect", lambda connection: connection)
    missing_table = Connection(exists=False)
    with pytest.raises(ValueError, match="must already exist"):
        await migration.apply(missing_table)
    assert migration.ADD_COLUMN not in missing_table.executed
    assert any("RELEASE_LOCK" in statement for statement in missing_table.executed)
    locked = Connection(acquired=0)
    with pytest.raises(RuntimeError, match="schema migration lock"):
        await migration.apply(locked)
    assert locked.executed == []


def test_snapshot_is_column_metadata_only_and_cannot_overwrite_the_before_state(
    tmp_path,
):
    target = tmp_path / "before.json"
    audit.write_snapshot(target, traffic_snapshot())
    snapshot = json.loads(target.read_text())
    assert snapshot["tables"]["traffic_data"]["traffic_count"] == {
        "type": "INT",
        "nullable": True,
    }
    assert "not a restorable database backup" in snapshot["scope"]
    with pytest.raises(FileExistsError):
        audit.write_snapshot(target, {})
    assert "traffic_data" in target.read_text()


def test_configuration_escapes_credentials_and_cli_errors_never_print_them(
    monkeypatch, capsys
):
    password = "synthetic_secret_with_@_and_:/"
    for key, value in {
        "DB_HOST": "localhost",
        "DB_PORT": "3306",
        "DB_USER": "audit",
        "DB_NAME": "schema_test",
        "DB_PASSWORD": password,
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(audit, "load_dotenv", lambda _: None)
    url = audit.database_url(Path("unused.env"))
    assert url.password == password and url.database == "schema_test"

    async def fail(_):
        raise RuntimeError(password)

    monkeypatch.setattr(audit, "run", fail)
    assert audit.main([]) == 1
    output = capsys.readouterr().out
    assert password not in output and "localhost" not in output
    assert json.loads(output)["error_type"] == "RuntimeError"


migration18 = import_module(
    "scripts.migrations.0018_allow_nullable_employee_login_code"
)


def test_0018_preserves_live_type_default_and_comment_including_quoted_null_text():
    original = "CREATE TABLE `employees` (\n  `login_code` int(11) unsigned NOT NULL DEFAULT 123456 COMMENT 'legacy NOT NULL code',\n  KEY `ix_login` (`login_code`)\n)"
    assert (
        migration18.nullable_definition(original)
        == "`login_code` int(11) unsigned NULL DEFAULT 123456 COMMENT 'legacy NOT NULL code'"
    )
    with pytest.raises(ValueError, match="manual review"):
        migration18.nullable_definition(
            "  `login_code` varchar(20) NOT NULL DEFAULT '123456',"
        )


class EmployeeConnection(Connection):
    def __init__(self, *, nullable=False, column_type=None):
        super().__init__()
        self.nullable = nullable
        self.column_type = column_type if column_type is not None else mysql.INTEGER()

    def has_table(self, name):
        assert name == "employees"
        return True

    def get_columns(self, name):
        assert name == "employees"
        return [
            {"name": "login_code", "type": self.column_type, "nullable": self.nullable}
        ]

    async def execute(self, statement, params=None):
        sql = str(statement)
        self.executed.append(sql)
        if sql.startswith("SHOW CREATE TABLE"):
            return SimpleNamespace(
                first=lambda: (
                    "employees",
                    "CREATE TABLE `employees` (\n  `login_code` int(11) NOT NULL DEFAULT 42,\n  KEY `ix_login` (`login_code`)\n)",
                )
            )
        if sql.startswith("ALTER TABLE"):
            self.nullable = True


@pytest.mark.asyncio
async def test_0018_is_idempotent_changes_only_nullable_and_refuses_non_integer(
    monkeypatch,
):
    monkeypatch.setattr(migration18, "inspect", lambda connection: connection)
    connection = EmployeeConnection()
    assert await migration18.apply(connection) is True
    assert await migration18.apply(connection) is False
    alters = [sql for sql in connection.executed if sql.startswith("ALTER TABLE")]
    assert alters == [
        "ALTER TABLE `employees` MODIFY COLUMN `login_code` int(11) NULL DEFAULT 42"
    ]
    assert connection.commits == 1
    assert sum("RELEASE_LOCK" in sql for sql in connection.executed) == 2
    unsupported = EmployeeConnection(column_type=String(20))
    with pytest.raises(ValueError, match="existing integer"):
        await migration18.apply(unsupported)
    assert not any(sql.startswith("ALTER TABLE") for sql in unsupported.executed)
