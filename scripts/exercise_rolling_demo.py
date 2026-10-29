"""Bounded LIVE HTTP write smoke for the registered synthetic Full demo (ID 9).

This intentionally leaves demo mutations for the operator's reset. It refuses
other tenant IDs, checks private enrollment and authenticated tenancy before
every group, and never prints credentials, tokens, bodies or internal logs.
No POS/OAuth requests, customer writes, migrations or seeding are performed.
"""

from __future__ import annotations

import argparse
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from decimal import Decimal
import io
import json
import logging
from pathlib import Path
import re
import secrets
import sys
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

ALLOWED_RESTAURANT = 9


class SmokeFailure(Exception):
    def __init__(self, summary):
        self.summary = summary
        super().__init__("Synthetic demo write check failed")


def enrolled_full_demo(registry):
    """An enrollment entry cannot relax the explicit ID9-only write boundary."""
    enrolled = [
        item
        for item in registry["tenants"]
        if item["restaurant_id"] == ALLOWED_RESTAURANT and item["tier"] == "full"
    ]
    if len(enrolled) != 1:
        raise SmokeFailure({"error_type": "DemoEnrollmentMismatch"})
    return enrolled[0]


def safe_failure(error=None, body=None):
    """Keep only validation locations or SQL column identifiers, never values."""
    summary = {"error_type": type(error).__name__ if error else "HTTPError"}
    if error is not None and hasattr(error, "errors"):
        summary["validation"] = [
            {"loc": list(item["loc"]), "type": item["type"]}
            for item in error.errors()[:5]
        ]
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, list):
        summary["validation"] = [
            {"loc": item.get("loc"), "type": item.get("type")} for item in detail[:5]
        ]
    candidates = [str(detail)] if isinstance(detail, str) else []
    seen = set()

    def collect(value):
        if value is None or id(value) in seen:
            return
        seen.add(id(value))
        original = getattr(value, "orig", None)
        if original is not None:
            args = getattr(original, "args", ())
            if args and isinstance(args[0], int):
                summary["database_error_code"] = args[0]
                if len(args) > 1:
                    candidates.append(str(args[1]))
        for child in getattr(value, "exceptions", ()):
            collect(child)
        collect(original)
        collect(getattr(value, "__cause__", None))
        collect(getattr(value, "__context__", None))

    collect(error)
    for candidate in candidates:
        match = re.search(
            r"(?:[Cc]olumn|[Ff]ield) ['`]([A-Za-z_][A-Za-z_0-9]*)['`]", candidate
        )
        if match:
            summary["column"] = match.group(1)
            break
    return summary


async def exercise(*, employee_only=False):
    import httpx
    from sqlalchemy import func, select
    from main import app
    from app.demo.blueprint import validate_marker
    from app.demo.registry import read_registry
    from app.db.session import AsyncSessionLocal, Base, async_engine

    tenant = enrolled_full_demo(read_registry())
    tables = Base.metadata.tables
    results = []
    state = {}
    suffix = secrets.token_hex(5)
    today = datetime.now(ZoneInfo("America/Boise")).date().isoformat()

    async def owned(table_name, identity):
        table = tables[table_name]
        primary = list(table.primary_key.columns)
        if len(primary) != 1:
            raise SmokeFailure({"error_type": "UnsupportedOwnershipCheck"})
        async with AsyncSessionLocal() as db:
            owner = await db.scalar(
                select(table.c.restaurant_id).where(primary[0] == identity)
            )
        if owner != ALLOWED_RESTAURANT:
            raise SmokeFailure({"error_type": "ResourceOwnershipMismatch"})

    async def stock(kind, identity):
        table = tables["inventory"]
        async with AsyncSessionLocal() as db:
            if kind == "ingredient":
                quantity = await db.scalar(
                    select(func.sum(table.c.quantity_on_hand)).where(
                        table.c.restaurant_id == ALLOWED_RESTAURANT,
                        table.c.ingredient_id == identity,
                    )
                )
            else:
                lots = tables["inventory_lots"]
                quantity = await db.scalar(
                    select(func.sum(lots.c.quantity)).where(
                        lots.c.restaurant_id == ALLOWED_RESTAURANT,
                        lots.c.batch_recipe_id == identity,
                    )
                )
        return Decimal(str(quantity or 0))

    async def original_sales_counts():
        sales = tables["sales"]
        async with AsyncSessionLocal() as db:
            return dict(
                (
                    await db.execute(
                        select(sales.c.restaurant_id, func.count())
                        .where(sales.c.restaurant_id.in_([1, 2, 3, 4, 5]))
                        .group_by(sales.c.restaurant_id)
                    )
                ).all()
            )

    before_original = await original_sales_counts()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=True),
            base_url="http://demo.local/api/v1/",
        ) as client:

            async def request(label, method, path, **kwargs):
                try:
                    response = await client.request(method, path, **kwargs)
                except Exception as error:
                    summary = {
                        "step": label,
                        "status": "exception",
                        **safe_failure(error),
                    }
                    results.append(summary)
                    raise SmokeFailure(summary) from None
                try:
                    body = response.json()
                except ValueError:
                    body = None
                if response.status_code not in (200, 201, 204):
                    summary = {
                        "step": label,
                        "status": response.status_code,
                        **safe_failure(body=body),
                    }
                    results.append(summary)
                    raise SmokeFailure(summary)
                results.append({"step": label, "status": response.status_code})
                return body

            login = await request(
                "login",
                "POST",
                "auth/login",
                data={"username": tenant["username"], "password": tenant["password"]},
            )
            client.headers["Authorization"] = "Bearer " + login["access_token"]

            async def guard(group):
                identity = await request(group + ":identity", "GET", "auth/me")
                identity = identity.get("user", {})
                if (
                    identity.get("restaurant_id") != ALLOWED_RESTAURANT
                    or identity.get("subscription_tier") != "full"
                ):
                    raise SmokeFailure({"error_type": "AuthenticatedTenantMismatch"})
                async with AsyncSessionLocal() as db:
                    row = (
                        (
                            await db.execute(
                                select(tables["restaurants"]).where(
                                    tables["restaurants"].c.restaurant_id
                                    == ALLOWED_RESTAURANT
                                )
                            )
                        )
                        .mappings()
                        .one()
                    )
                    if (
                        not validate_marker(row.settings, tenant["token"])
                        or row.pos_connected
                        or row.pos_access_token
                        or row.pos_mode != "none"
                    ):
                        raise SmokeFailure(
                            {"error_type": "DemoProofOrIntegrationMismatch"}
                        )

            async def group(name, work):
                if employee_only and name not in {"bootstrap", "employee"}:
                    return
                await guard(name)
                try:
                    await work()
                except SmokeFailure:
                    return
                except Exception as error:
                    results.append(
                        {
                            "step": name + ":invariant",
                            "status": "failed",
                            **safe_failure(error),
                        }
                    )

            async def bootstrap():
                supplier_body = await request(
                    "read_suppliers", "GET", "inventory/suppliers"
                )
                state["supplier"] = supplier_body["data"][0]
                await owned("supplier", state["supplier"]["supplier_id"])
                ingredients = await request(
                    "read_ingredients", "GET", "menu/ingredients/with-suppliers"
                )
                state["ingredient"] = next(
                    item for item in ingredients if item["name"] == "Tomato"
                )
                await owned("ingredients", state["ingredient"]["ingredient_id"])
                batches = await request(
                    "read_batches", "GET", "prep/view_batch_recipes"
                )
                state["batch"] = next(
                    item for item in batches if item["name"] == "Fresh tomato salsa"
                )
                await owned("batch_recipes", state["batch"]["batch_recipe_id"])

            await group("bootstrap", bootstrap)

            async def employee():
                roles = await request("read_roles", "GET", "admin/roles")
                role_id = next(
                    item["role_id"] for item in roles if item["name"] == "Admin"
                )
                await owned("roles", role_id)
                body = await request(
                    "employee_create_no_login_code",
                    "POST",
                    "admin/employees",
                    json={
                        "name": "Synthetic Smoke Operator",
                        "email": f"smoke-{suffix}@example.com",
                        "username": f"smoke-{suffix}",
                        "phone": None,
                        "password": secrets.token_urlsafe(24),
                        "role_id": role_id,
                        "pay_rate": 12.5,
                        "employment_type": "hourly",
                        "preferences": {},
                    },
                )
                assert body["login_code"] is None
                state["created_employee_id"] = body["employee_id"]
                await owned("employees", body["employee_id"])
                disabled = await request(
                    "employee_disable_created_account",
                    "DELETE",
                    f"admin/employees/{body['employee_id']}",
                )
                assert disabled["is_active"] is False
                state["created_employee_disabled"] = True

            await group("employee", employee)

            async def catalog():
                plain = await request(
                    "ingredient_create_no_offer",
                    "POST",
                    "menu/ingredients/upsert",
                    json={
                        "ingredient_id": None,
                        "name": f"Synthetic Smoke Plain {suffix}",
                        "unit": "kg",
                        "category": "Smoke",
                        "suppliers": [],
                    },
                )
                await owned("ingredients", plain["ingredient_id"])
                offer = {
                    "supplier_id": state["supplier"]["supplier_id"],
                    "unit": "kg",
                    "cost_per_unit": 1.25,
                    "lead_time_days": 0,
                    "pack_size": 1,
                    "quantity_per_pack_item": 1,
                    "preferred": False,
                    "shelf_life_days": 7,
                }
                linked = await request(
                    "ingredient_create_with_offer",
                    "POST",
                    "menu/ingredients/upsert",
                    json={
                        "ingredient_id": None,
                        "name": f"Synthetic Smoke Linked {suffix}",
                        "unit": "kg",
                        "category": "Smoke",
                        "suppliers": [offer],
                    },
                )
                await owned("ingredients", linked["ingredient_id"])
                state["linked"] = linked["ingredient"]
                state["offer"] = linked["ingredient"]["suppliers"][0]
                await owned(
                    "ingredient_supplier", state["offer"]["ingredient_supplier_id"]
                )

            await group("catalog", catalog)

            async def supplier():
                record = state["supplier"]
                await owned("supplier", record["supplier_id"])
                await request(
                    "supplier_edit",
                    "PATCH",
                    "inventory/update-supplier",
                    json={
                        "supplier_id": record["supplier_id"],
                        "name": record["name"],
                        "contact_info": "Synthetic live smoke contact",
                        "rating": 4.5,
                        "is_active": True,
                        "contract_status": "Active",
                    },
                )

            await group("supplier", supplier)

            async def menu():
                ingredient = state["ingredient"]["ingredient_id"]
                await owned("ingredients", ingredient)
                payload = {
                    "name": f"Synthetic Smoke Recipe {suffix}",
                    "description": "Synthetic live API smoke",
                    "ingredients": [
                        {
                            "type": "ingredient",
                            "reference_id": ingredient,
                            "quantity": 0.01,
                            "unit": "kg",
                        }
                    ],
                }
                recipe = await request(
                    "recipe_create", "POST", "menu/recipes", json=payload
                )
                recipe_id = recipe["recipe_id"]
                await owned("recipes", recipe_id)
                payload["name"] += " edited"
                payload["ingredients"][0]["quantity"] = 0.02
                await request(
                    "recipe_update", "PATCH", f"menu/recipes/{recipe_id}", json=payload
                )
                item = await request(
                    "menu_create",
                    "POST",
                    "menu/create",
                    json={
                        "name": f"Synthetic Smoke Menu {suffix}",
                        "price": 9.75,
                        "category": "Smoke",
                        "recipes": [recipe_id],
                    },
                )
                item_id = item["menu_item_id"]
                await owned("menu_items", item_id)
                await request(
                    "menu_update",
                    "PATCH",
                    f"menu/menu_items/{item_id}",
                    json={"price": 10.25, "recipes": [recipe_id]},
                )

            await group("menu", menu)

            async def purchasing():
                ingredient = state["linked"]["ingredient_id"]
                offer = state["offer"]["ingredient_supplier_id"]
                supplier_id = state["supplier"]["supplier_id"]
                await owned("ingredients", ingredient)
                await owned("ingredient_supplier", offer)
                await owned("supplier", supplier_id)
                order = await request(
                    "cart_create",
                    "POST",
                    "inventory/purchase_orders",
                    json={
                        "supplier_id": supplier_id,
                        "expected_delivery_date": today,
                        "items": [],
                        "notes": "Synthetic live API smoke",
                    },
                )
                order_id = order["order_id"]
                await owned("purchase_orders", order_id)
                line = await request(
                    "cart_add_line",
                    "POST",
                    f"inventory/purchase_orders/{order_id}/items",
                    json={
                        "ingredient_id": ingredient,
                        "ingredient_supplier_id": offer,
                        "quantity_ordered": 2.5,
                        "unit": "kg",
                        "unit_price": 1.25,
                        "pack_quantity": 1,
                    },
                )
                line_id = line["order_item_id"]
                await owned("purchase_order_items", line_id)
                await request(
                    "cart_update_line",
                    "PATCH",
                    f"inventory/purchase_orders/{order_id}/items/{line_id}",
                    json={"quantity_ordered": 3.25, "unit_price": 2},
                )
                await request(
                    "cart_send",
                    "PATCH",
                    f"inventory/purchase_orders/{order_id}/status",
                    params={"status": "pending"},
                )
                before = await stock("ingredient", ingredient)
                payload = {
                    "actual_delivery_date": today,
                    "received_items": [
                        {"order_item_id": line_id, "quantity_received": 3}
                    ],
                }
                received = await request(
                    "cart_receive",
                    "POST",
                    f"inventory/purchase_orders/{order_id}/receive",
                    json=payload,
                )
                after = await stock("ingredient", ingredient)
                assert received[
                    "newly_received_item_count"
                ] == 1 and after - before == Decimal(3)
                replay = await request(
                    "cart_receive_retry",
                    "POST",
                    f"inventory/purchase_orders/{order_id}/receive",
                    json=payload,
                )
                assert (
                    replay["receipt_mode"] == "already_received"
                    and await stock("ingredient", ingredient) == after
                )
                state["received_ingredient_id"] = ingredient

            await group("purchasing", purchasing)

            async def prep():
                batch = state["batch"]["batch_recipe_id"]
                await owned("batch_recipes", batch)
                record = await request(
                    "prep_schedule_create",
                    "POST",
                    "prep/schedule",
                    json={
                        "batch_recipe_id": batch,
                        "prep_date": today,
                        "quantity_needed": 0.25,
                    },
                )
                prep_id = record["prep_id"]
                await owned("prep_schedule", prep_id)
                await request(
                    "prep_start",
                    "PATCH",
                    f"prep/schedule/{prep_id}",
                    json={
                        "status": "in_progress",
                        "prep_time_minutes_actual": None,
                        "prep_batch_count": None,
                    },
                )
                before = await stock("batch", batch)
                payload = {
                    "status": "completed",
                    "prep_time_minutes_actual": 3,
                    "prep_batch_count": 0.05,
                }
                await request(
                    "prep_complete", "PATCH", f"prep/schedule/{prep_id}", json=payload
                )
                after = await stock("batch", batch)
                assert after - before == Decimal("0.25")
                replay = await request(
                    "prep_complete_retry",
                    "PATCH",
                    f"prep/schedule/{prep_id}",
                    json=payload,
                )
                assert (
                    replay["inventory_update"]["message"]
                    == "Production already finalized"
                )
                assert await stock("batch", batch) == after

            await group("prep", prep)

            async def waste():
                ingredient = state["received_ingredient_id"]
                await owned("ingredients", ingredient)
                before = await stock("ingredient", ingredient)
                payload = {
                    "ingredient_id": ingredient,
                    "quantity_wasted": 0.1,
                    "unit": "kg",
                    "waste_type": "waste",
                    "reason": "manual_entry",
                    "notes": "Synthetic live API smoke",
                    "request_key": str(uuid4()),
                }
                result = await request(
                    "waste_create", "POST", "prep/waste-logs", json=payload
                )
                after = await stock("ingredient", ingredient)
                assert before - after == Decimal("0.1")
                replay = await request(
                    "waste_retry", "POST", "prep/waste-logs", json=payload
                )
                assert (
                    replay["report_id"] == result["report_id"]
                    and await stock("ingredient", ingredient) == after
                )

            await group("waste", waste)

            async def settings():
                original = await request(
                    "settings_read", "GET", "settings/restaurant_settings"
                )
                value = int(original["eod_run_after_close_mins"]) + 1
                changed = await request(
                    "settings_update",
                    "PUT",
                    "settings/restaurant_settings",
                    json={"eod_run_after_close_mins": value},
                )
                assert changed["eod_run_after_close_mins"] == value
                await request(
                    "settings_restore",
                    "PUT",
                    "settings/restaurant_settings",
                    json={
                        "eod_run_after_close_mins": original["eod_run_after_close_mins"]
                    },
                )

            await group("settings", settings)
        after_original = await original_sales_counts()
        assert before_original == after_original
        return {
            "restaurant_id": ALLOWED_RESTAURANT,
            "results": results,
            "failures": [
                item for item in results if item["status"] not in (200, 201, 204)
            ],
            "original_restaurant_sales_counts_unchanged": True,
            "created_employee_id": state.get("created_employee_id"),
            "created_employee_disabled": state.get("created_employee_disabled", False),
            "reset_required": True,
        }
    finally:
        await async_engine.dispose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--employee-only",
        action="store_true",
        help="Run only account creation/disable after enrollment and ownership checks",
    )
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    captured = io.StringIO()
    try:
        with redirect_stdout(captured), redirect_stderr(captured):
            report = asyncio.run(exercise(employee_only=args.employee_only))
    except Exception as error:
        report = {
            "failures": [
                (
                    error.summary
                    if isinstance(error, SmokeFailure)
                    else safe_failure(error)
                )
            ],
            "aborted": True,
            "reset_required": True,
        }
    # Captured internal output is discarded; it can contain SQL values or auth context.
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
