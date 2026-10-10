import pytest_asyncio
from tests.domain_fixtures import db
from app.db.models.restaurants_orm import Restaurant


@pytest_asyncio.fixture
async def catalog_db(db):
    db.add_all([Restaurant(restaurant_id=1, name="Main"), Restaurant(restaurant_id=2, name="Other")])
    await db.commit()
    return db
