"""Create/reset only a cryptographically registered demonstration tenant.

Synthetic history is rebuilt once per local day; IDs may change, credentials do not.
No customer row is touched and no external POS/weather provider is contacted.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, insert, select, update

import app.db.models  # Register metadata before resolving table dependencies.
from app.db.session import Base
from app.demo.blueprint import (
    HISTORY_DAYS,
    INGREDIENTS,
    MARKER_KEY,
    MENU,
    TIMEZONE,
    VERSION,
    sales_rows,
    validate_marker,
)


async def seed_demo(db, restaurant_id, token, *, today=None, force=False):
    from app.utils.job_lock import job_lock

    async with job_lock(db, restaurant_id, "demo refresh"):
        return await _seed_demo(db, restaurant_id, token, today=today, force=force)


async def _seed_demo(db, restaurant_id, token, *, today=None, force=False):
    today = today or datetime.now(ZoneInfo(TIMEZONE)).date()
    tables = Base.metadata.tables
    restaurant = tables["restaurants"]
    row = (
        (
            await db.execute(
                select(restaurant)
                .where(restaurant.c.restaurant_id == restaurant_id)
                .with_for_update()
            )
        )
        .mappings()
        .one()
    )
    if not validate_marker(row.settings, token):
        raise ValueError(
            "Refusing refresh: this is not the registered rolling demo tenant"
        )
    config = dict(row.settings[MARKER_KEY])
    if config.get("anchor_date") == today.isoformat() and not force:
        return False
    if row.pos_connected or row.pos_access_token or row.pos_mode != "none":
        raise ValueError(
            "Disconnect external integrations before resetting a demo tenant"
        )
    # Retain login/role identities. Child rows are deleted before referenced parents.
    for table in reversed(Base.metadata.sorted_tables):
        if "restaurant_id" in table.c and table.name not in {
            "restaurants",
            "employees",
            "roles",
            "permissions",
            "role_permissions",
        }:
            await db.execute(
                delete(table).where(table.c.restaurant_id == restaurant_id)
            )
    employee_id = (
        (
            await db.execute(
                select(tables["employees"].c.employee_id)
                .where(tables["employees"].c.restaurant_id == restaurant_id)
                .order_by(tables["employees"].c.employee_id)
            )
        )
        .scalars()
        .first()
    )

    # Earlier fixture versions used .test email addresses, which EmailStr rejects on edit.
    for table_name, id_name in [
        ("restaurants", "restaurant_id"),
        ("employees", "employee_id"),
    ]:
        table = tables[table_name]
        contacts = (
            await db.execute(
                select(table.c[id_name], table.c.email).where(
                    table.c.restaurant_id == restaurant_id
                )
            )
        ).all()
        for contact_id, email in contacts:
            if email and email.endswith("@example.test"):
                await db.execute(
                    update(table)
                    .where(
                        table.c.restaurant_id == restaurant_id,
                        table.c[id_name] == contact_id,
                    )
                    .values(email=email.removesuffix("@example.test") + "@example.com")
                )

    async def add(table_name, **values):
        result = await db.execute(
            insert(tables[table_name]).values(restaurant_id=restaurant_id, **values)
        )
        return result.inserted_primary_key[0]

    admin_role = (
        await db.execute(
            select(tables["roles"].c.role_id).where(
                tables["roles"].c.restaurant_id == restaurant_id,
                tables["roles"].c.name == "Admin",
            )
        )
    ).scalar_one()
    for permission_name in [
        "tenant_info",
        "employees",
        "roles",
        "alerts",
        "activity_logs",
        "system_check",
        "edit_menu",
        "upload_sales",
        "restaurant_settings",
    ]:
        permission = (
            await db.execute(
                select(tables["permissions"].c.permission_id).where(
                    tables["permissions"].c.restaurant_id == restaurant_id,
                    tables["permissions"].c.name == permission_name,
                )
            )
        ).scalar_one_or_none()
        if permission is None:
            permission = await add(
                "permissions",
                name=permission_name,
                description="Demo administrator workflow",
            )
        existing_link = (
            await db.execute(
                select(tables["role_permissions"].c.role_id).where(
                    tables["role_permissions"].c.restaurant_id == restaurant_id,
                    tables["role_permissions"].c.role_id == admin_role,
                    tables["role_permissions"].c.permission_id == permission,
                )
            )
        ).first()
        if not existing_link:
            await add("role_permissions", role_id=admin_role, permission_id=permission)
    for role_name in ["Manager", "Kitchen"]:
        exists = (
            await db.execute(
                select(tables["roles"].c.role_id).where(
                    tables["roles"].c.restaurant_id == restaurant_id,
                    tables["roles"].c.name == role_name,
                )
            )
        ).scalar_one_or_none()
        if exists is None:
            await add("roles", name=role_name, description="Synthetic demo role")
    suppliers = [
        await add(
            "supplier",
            name=name,
            type="Wholesale",
            region="Idaho",
            contact_info="Synthetic demo supplier",
            website="https://example.test",
            contract_status="Active",
            contract_start_date=today - timedelta(days=90),
            contract_end_date=today + timedelta(days=275),
        )
        for name in ["Demo Valley Produce", "Demo Pantry Supply"]
    ]
    ingredient_ids, offer_ids, inventory_ids = {}, {}, {}
    for index, (name, category, cost, stock, shelf) in enumerate(INGREDIENTS):
        ingredient_ids[name] = await add(
            "ingredients",
            name=name,
            unit="kg",
            category=category,
            abc_class="A" if index < 3 else "B",
            max_stock_level=stock * 2,
            policy_type="fresh_perishable" if shelf < 15 else "stable_stocked",
            policy_assignment_mode="manual",
            target_service_level=0.95,
            service_level_z=1.65,
        )
        offer_ids[name] = await add(
            "ingredient_supplier",
            ingredient_id=ingredient_ids[name],
            supplier_id=suppliers[index % 2],
            unit="kg",
            cost_per_unit=cost,
            lead_time_days=2,
            review_period_days=3,
            order_schedule_type="every_n_days",
            order_schedule_anchor_date=today - timedelta(days=3),
            cadence_source="manual",
            shelf_life_days=shelf,
            preferred=True,
            pack_size=1,
            quantity_per_pack_item=5,
            min_order_quantity=5,
            supplier_priority=1,
            spoilage_rate=0.02,
        )
        inventory_ids[name] = await add(
            "inventory",
            ingredient_id=ingredient_ids[name],
            unit="kg",
            quantity_on_hand=stock,
            min_stock_level=stock * 0.3,
            last_delivery_date=today - timedelta(days=1),
            spoilage_expected_date=today + timedelta(days=shelf - 1),
            shelf_life_days=shelf,
            last_audit_quantity=stock,
            last_audit_timestamp=datetime.combine(today, datetime.min.time()),
        )
        for age, fraction, expiry in [(1, 0.75, shelf - 1), (2, 0.25, 1)]:
            await add(
                "inventory_lots",
                inventory_id=inventory_ids[name],
                ingredient_id=ingredient_ids[name],
                ingredient_supplier_id=offer_ids[name],
                delivery_date=today - timedelta(days=age),
                spoilage_expected_date=today + timedelta(days=expiry),
                quantity=stock * fraction,
                total_received=stock * fraction,
                unit="kg",
                status="available",
                receipt_source="synthetic_demo",
            )
    batch = await add(
        "batch_recipes",
        name="Fresh tomato salsa",
        description="Synthetic demo recipe; 5 kg yield.",
        yield_quantity=5,
        yield_unit="kg",
        estimated_prep_time_minutes=25,
        shelf_life_days=3,
    )
    await add(
        "batch_recipe_ingredients",
        batch_recipe_id=batch,
        reference_id=ingredient_ids["Tomato"],
        ingredient_type="ingredient",
        quantity_used=5,
        unit="kg",
    )
    batch_inventory = await add(
        "inventory",
        ingredient_id=None,
        unit="kg",
        quantity_on_hand=12,
        min_stock_level=2,
        last_delivery_date=today,
        spoilage_expected_date=today + timedelta(days=2),
        shelf_life_days=3,
    )
    await add(
        "inventory_lots",
        inventory_id=batch_inventory,
        batch_recipe_id=batch,
        delivery_date=today,
        spoilage_expected_date=today + timedelta(days=2),
        quantity=12,
        total_received=12,
        unit="kg",
        status="available",
        receipt_source="synthetic_demo",
    )
    menu_ids = []
    for name, price, _, components, salsa in MENU:
        item = await add(
            "menu_items",
            name=name,
            price=price,
            category=(
                "Bowls"
                if "bowl" in name
                else "Salads" if "salad" in name else "Specials"
            ),
        )
        menu_ids.append(item)
        recipe = await add("recipes", name=name, description="Synthetic demo recipe")
        await add("menu_item_recipes", menu_item_id=item, recipe_id=recipe)
        for ingredient, quantity in components.items():
            await add(
                "recipe_ingredients",
                recipe_id=recipe,
                reference_id=ingredient_ids[ingredient],
                ingredient_type="ingredient",
                quantity_used=quantity,
                unit="kg",
            )
        if salsa:
            await add(
                "recipe_ingredients",
                recipe_id=recipe,
                reference_id=batch,
                ingredient_type="batch",
                quantity_used=salsa,
                unit="kg",
            )
    await db.execute(
        insert(tables["sales"]), list(sales_rows(today, restaurant_id, menu_ids))
    )
    # Historical purchasing spend for ingredient trends, with current receivable/draft orders.
    for offset in range(0, 91, 7):
        for supplier_index, supplier in enumerate(suppliers):
            status = "pending" if offset == 0 else "delivered"
            order = await add(
                "purchase_orders",
                supplier_id=supplier,
                order_date=today - timedelta(days=offset + 2),
                expected_delivery_date=(
                    today + timedelta(days=supplier_index)
                    if offset == 0
                    else today - timedelta(days=offset)
                ),
                actual_delivery_date=(
                    None if offset == 0 else today - timedelta(days=offset)
                ),
                status=status,
                notes="Synthetic demo purchase",
                total_order_price=0,
            )
            total = Decimal(0)
            for index, (name, _, cost, _, _) in enumerate(INGREDIENTS):
                if index % 2 != supplier_index:
                    continue
                price = Decimal(
                    str(round(cost * (1 + 0.06 * sin_price(offset, index)), 2))
                )
                quantity = 20
                total += price * quantity
                order_item = await add(
                    "purchase_order_items",
                    order_id=order,
                    ingredient_id=ingredient_ids[name],
                    ingredient_supplier_id=offer_ids[name],
                    pack_quantity=5,
                    pack_count=4,
                    quantity_ordered=quantity,
                    quantity_received=0 if offset == 0 else quantity,
                    unit="kg",
                    unit_price=price,
                    total_item_price=price * quantity,
                )
                if offset > 0:
                    shelf_life = INGREDIENTS[index][4]
                    received_day = today - timedelta(days=offset)
                    await add(
                        "inventory_lots",
                        inventory_id=inventory_ids[name],
                        ingredient_id=ingredient_ids[name],
                        ingredient_supplier_id=offer_ids[name],
                        purchase_order_id=order,
                        purchase_order_item_id=order_item,
                        delivery_date=received_day,
                        spoilage_expected_date=received_day
                        + timedelta(days=shelf_life),
                        quantity=0,
                        total_received=quantity,
                        unit="kg",
                        status="used",
                        receipt_source="purchase_order",
                    )
            await db.execute(
                update(tables["purchase_orders"])
                .where(
                    tables["purchase_orders"].c.order_id == order,
                    tables["purchase_orders"].c.restaurant_id == restaurant_id,
                )
                .values(total_order_price=total)
            )
    await add(
        "purchase_orders",
        supplier_id=suppliers[0],
        order_date=today,
        expected_delivery_date=today + timedelta(days=2),
        status="cart",
        notes="Synthetic demo draft",
        total_order_price=0,
    )
    for offset in range(-3, 31):
        day = today - timedelta(days=offset)
        finished = offset > 0
        prep_id = await add(
            "prep_schedule",
            batch_recipe_id=batch,
            assigned_employee_id=employee_id,
            prep_date=day,
            quantity_needed=10,
            quantity_prepped=10 if finished else 0,
            prep_batch_count=2,
            prep_time_minutes_estimated=50,
            prep_time_minutes_actual=45 + (offset % 8) if finished else None,
            status="completed" if finished else "scheduled",
            created_at=datetime.combine(day - timedelta(days=1), datetime.min.time()),
        )
        if finished:
            # Exhausted historical output retains replay provenance without inflating today's stock.
            await add(
                "inventory_lots",
                inventory_id=batch_inventory,
                batch_recipe_id=batch,
                prep_id=prep_id,
                receipt_source="batch_production",
                delivery_date=day,
                spoilage_expected_date=day + timedelta(days=3),
                quantity=0,
                total_received=10,
                unit="kg",
                status="used",
            )
            await add(
                "inventory_usage_log",
                inventory_id=inventory_ids["Tomato"],
                ingredient_id=ingredient_ids["Tomato"],
                used_quantity=10,
                unit="kg",
                used_date=datetime.combine(day, datetime.min.time()).replace(hour=9),
                business_date=day,
                usage_type="batch_production",
                reference_type="prep",
                reference_id=prep_id,
                notes="Synthetic historical prep input",
            )
    # Unit-labelled stock movements/waste are fixture events, never fake live UI metrics.
    for offset in range(30):
        day = today - timedelta(days=offset)
        for index, (name, _, _, _, _) in enumerate(INGREDIENTS):
            for kind, quantity in [
                ("sale", round(2 + 0.3 * index + 0.1 * (offset % 4), 2)),
                ("waste", round(0.1 + 0.03 * (offset % 5), 2)),
            ]:
                await add(
                    "inventory_usage_log",
                    inventory_id=inventory_ids[name],
                    ingredient_id=ingredient_ids[name],
                    used_quantity=quantity,
                    unit="kg",
                    used_date=datetime.combine(day, datetime.min.time()).replace(
                        hour=20
                    ),
                    business_date=day,
                    usage_type=kind,
                    reference_type="other",
                    notes="Synthetic demonstration movement",
                )
    await add(
        "alerts",
        employee_id=employee_id,
        role="Admin",
        alert_type="LowStock",
        message="Demo: review lettuce stock before the dinner service.",
        date_created=datetime.combine(today, datetime.min.time()).replace(hour=9),
        severity="warning",
        status="Active",
        meta={"ingredient_id": ingredient_ids["Lettuce"], "demo": True},
    )
    coverage = {
        "start_date": (today - timedelta(days=HISTORY_DAYS - 1)).isoformat(),
        "end_date": today.isoformat(),
    }
    config["anchor_date"] = today.isoformat()
    settings = {
        **row.settings,
        MARKER_KEY: config,
        "sales_history_coverage": coverage,
        "sales_observations": {},
        "inventory_deduction_mode": "eod",
    }
    await db.execute(
        update(restaurant)
        .where(restaurant.c.restaurant_id == restaurant_id)
        .values(
            settings=settings,
            expiry_date=today + timedelta(days=365),
            last_eod_run_date=today - timedelta(days=1),
        )
    )
    await db.flush()
    # Use the same production strategy/persistence/accuracy owners, with a deterministic
    # no-training policy. Historical creation dates simulate issue times for this fixture.
    from app.services.forecasting.pipeline import ForecastingEngine

    class DemoEngine(ForecastingEngine):
        async def should_retrain_model(self, *args, **kwargs):
            return False

    for offset in [35, 28, 21, 14, 7, 0]:
        origin = today - timedelta(days=offset)
        engine = DemoEngine(db, restaurant_id, row.subscription_tier)
        await engine.run_forecasting_pipeline(
            forecast_date=origin, horizon_days=30, reorder_horizon_days=30, commit=False
        )
        await db.execute(
            update(tables["forecasts"])
            .where(
                tables["forecasts"].c.restaurant_id == restaurant_id,
                tables["forecasts"].c.forecast_period_start
                == origin + timedelta(days=1),
            )
            .values(
                created_at=datetime.combine(origin, datetime.min.time()).replace(
                    hour=23
                )
            )
        )
    from app.services.forecasting.accuracy_service import ForecastAccuracyService

    accuracy = ForecastAccuracyService(db, restaurant_id)
    await accuracy.evaluate_and_record_accuracy(today)
    await accuracy.evaluate_and_record_daily_forecast_accuracy(today)
    from app.services.eod.service import EODService

    eod = EODService(db, restaurant_id, row.subscription_tier, employee_id)
    # Reuse the canonical frozen current-day forecast, preserving its explicit fallback label.
    await eod.finalize_end_of_day_summary(today, commit=False)
    await db.execute(
        update(restaurant)
        .where(restaurant.c.restaurant_id == restaurant_id)
        .values(last_eod_run_date=today)
    )
    return True


def sin_price(offset, index):
    from math import sin

    return sin(offset / 14 + index)
