"""Keep implemented layer boundaries and historical ORM data explicit."""

import ast
import csv
import json
from importlib import import_module
from pathlib import Path

from sqlalchemy.orm import configure_mappers
from app.db.session import Base

ROOT = Path(__file__).resolve().parents[2]


def source_files():
    for directory in ["app", "tests", "scripts"]:
        yield from (ROOT / directory).rglob("*.py")
    yield ROOT / "main.py"


def test_http_routes_delegate_persistence_to_services():
    violations = []
    for path in (ROOT / "app/api/v1").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith(("app.repositories", "app.db.models")):
                    violations.append((path.name, node.lineno, node.module))
                if node.module.startswith("sqlalchemy") and any(
                    alias.name in {"select", "insert", "update", "delete", "text"}
                    for alias in node.names
                ):
                    violations.append((path.name, node.lineno, node.module))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "db":
                    if node.func.attr in {
                        "execute",
                        "add",
                        "delete",
                        "commit",
                        "rollback",
                    }:
                        violations.append((path.name, node.lineno, node.func.attr))
    assert not violations, violations


def test_repositories_leave_commit_and_rollback_to_workflows():
    violations = []
    for path in (ROOT / "app/repositories").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in {"commit", "rollback"}:
                    violations.append((str(path.relative_to(ROOT)), node.lineno))
    assert not violations, violations


def test_implemented_domains_use_explicit_owned_imports():
    violations = []
    for path in source_files():
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
                if node.module.startswith(
                    ("app.schemas", "app.repositories", "app.services")
                ):
                    assert all(alias.name != "*" for alias in node.names), path
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            for name in names:
                flat_repository = (
                    name.startswith("app.repositories.")
                    and name.count(".") == 2
                    and name != "app.repositories.base_repository"
                )
                flat_schema = name.startswith("app.schemas.") and name.count(".") == 2
                old_helpers = name.startswith(
                    ("app.services.helpers", "app.services.utils")
                )
                if flat_repository or flat_schema or old_helpers:
                    violations.append((str(path.relative_to(ROOT)), node.lineno, name))
    assert not violations, violations
    assert {path.name for path in (ROOT / "app/services").glob("*.py")} == {
        "__init__.py"
    }


def test_local_application_import_modules_exist_after_retirement():
    violations = []
    for path in source_files():
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                names = [node.module] if not node.level else []
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            for name in names:
                if not name or not name.startswith("app."):
                    continue
                target = ROOT.joinpath(*name.split("."))
                if (
                    not target.with_suffix(".py").is_file()
                    and not (target / "__init__.py").is_file()
                ):
                    violations.append((str(path.relative_to(ROOT)), node.lineno, name))
    assert not violations, violations


def test_retirement_preserves_table_registry_and_resolvable_relationships():
    import_module("app.db.models")
    configure_mappers()
    preserved = json.loads(
        (Path(__file__).parent / "preserved_tables.json").read_text()
    )
    assert set(preserved) <= set(Base.metadata.tables)
    assert set(preserved) <= {
        mapper.local_table.name for mapper in Base.registry.mappers
    }
    for table in Base.metadata.tables.values():
        for reference in table.foreign_keys:
            assert reference.column.table.name in Base.metadata.tables


def test_domain_ownership_inventory_exactly_matches_application_modules():
    rows = list(csv.DictReader((ROOT / "docs/BACKEND_DOMAIN_OWNERSHIP.csv").open()))
    mapped = [row["current_file"] for row in rows]
    actual = {str(path.relative_to(ROOT)) for path in (ROOT / "app").rglob("*.py")}
    assert len(mapped) == len(set(mapped))
    assert set(mapped) == actual
    assert all(row["target_owners"] and row["disposition"] for row in rows)
