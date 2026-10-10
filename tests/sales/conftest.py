import pytest_asyncio
from tests.domain_fixtures import db
from app.db.models.restaurants_orm import Restaurant
from app.db.models.menu_items_orm import MenuItem


@pytest_asyncio.fixture
async def sales_db(db):
    db.add_all([
        Restaurant(restaurant_id=1, name="Main", subscription_tier="basic", timezone="America/Boise",
            pos_provider="square", pos_connected=True, settings={"sales_channels": ["Delivery", "Walk-in"]}),
        Restaurant(restaurant_id=2, name="Other", subscription_tier="full", timezone="UTC"),
        MenuItem(menu_item_id=11, restaurant_id=1, name="Burger", price=10, category="Main", is_active=True),
        MenuItem(menu_item_id=12, restaurant_id=1, name="Fries", price=3, is_active=True),
        MenuItem(menu_item_id=13, restaurant_id=1, name="Archived", price=2, is_active=False),
        MenuItem(menu_item_id=21, restaurant_id=2, name="Burger", price=20, is_active=True),
    ])
    await db.commit()
    return db
