from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.db.models
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.ingredients_orm import Ingredient
from app.db.models.supplier_orm import Supplier
from app.db.session import Base
from app.services.purchasing.order_service import PurchaseOrderService
from tests.purchasing.helpers import DAY


@pytest.fixture(autouse=True)
def purchasing_date(monkeypatch):
    class PlanningDate(date):
        @classmethod
        def today(cls):
            return DAY

    monkeypatch.setattr("app.services.purchasing.order_service.date", PlanningDate)


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    # Explicit BEGIN makes SQLite savepoints participate in the outer transaction,
    # matching the transaction ownership exercised against MySQL in CI.
    @event.listens_for(engine.sync_engine, "connect")
    def connect(connection, _):
        connection.isolation_level = None

    @event.listens_for(engine.sync_engine, "begin")
    def begin(connection):
        connection.exec_driver_sql("BEGIN")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add_all([
            Ingredient(ingredient_id=101, restaurant_id=1, name="Tomato", unit="kg"),
            Ingredient(ingredient_id=102, restaurant_id=1, name="Garlic", unit="kg"),
            Ingredient(ingredient_id=103, restaurant_id=2, name="Tomato", unit="kg"),
            Supplier(supplier_id=302, restaurant_id=2, name="Produce Co"),
            IngredientSupplier(ingredient_supplier_id=203, restaurant_id=2,
                               ingredient_id=103, supplier_id=302, unit="kg", cost_per_unit=3.5, lead_time_days=3),
            Supplier(supplier_id=301, restaurant_id=1, name="Produce Co"),
            IngredientSupplier(ingredient_supplier_id=201, restaurant_id=1,
                               ingredient_id=101, supplier_id=301, unit="kg", cost_per_unit=3.5, lead_time_days=3),
            IngredientSupplier(ingredient_supplier_id=202, restaurant_id=1,
                               ingredient_id=102, supplier_id=301, unit="kg", cost_per_unit=5, lead_time_days=1),
        ])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.fixture
def service(db):
    return PurchaseOrderService(db, 1, "full", 7)
