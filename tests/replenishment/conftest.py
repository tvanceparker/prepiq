from tests.domain_fixtures import db
import pytest_asyncio
from datetime import date
from app.db.models.restaurants_orm import Restaurant
from app.db.models.ingredients_orm import Ingredient
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.inventory_orm import Inventory

DAY = date(2026, 4, 20)


@pytest_asyncio.fixture
async def replenishment_db(db):
    db.add_all(
        [
            Restaurant(
                restaurant_id=1,
                name="Kitchen",
                subscription_tier="full",
                timezone="UTC",
                forecast_length=7,
            ),
            Restaurant(
                restaurant_id=2, name="Other", subscription_tier="full", timezone="UTC"
            ),
            Inventory(
                inventory_id=401,
                restaurant_id=1,
                ingredient_id=101,
                unit="g",
                quantity_on_hand=0,
                shelf_life_days=5,
            ),
        ]
    )
    for item_id in [101, 102, 103]:
        ingredient = await db.get(Ingredient, item_id)
        ingredient.policy_type = "fresh_perishable"
        ingredient.policy_assignment_mode = "manual"
        ingredient.target_service_level = 0.90
    offer = await db.get(IngredientSupplier, 201)
    offer.lead_time_days = 1
    offer.pack_size = 2
    offer.quantity_per_pack_item = 0.125
    offer.review_period_days = 1
    offer.shelf_life_days = 5
    await db.commit()
    yield db
