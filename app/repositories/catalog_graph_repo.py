"""The tenant lock serializing supported catalog graph mutations."""
from sqlalchemy import select
from app.db.models.restaurants_orm import Restaurant
from app.repositories.base_repository import BaseRepository


class CatalogGraphRepository(BaseRepository):
    def __init__(self, db, restaurant_id):
        super().__init__(db, Restaurant, restaurant_id, pk_field="restaurant_id")

    async def lock_tenant(self):
        # Unlike an advisory lock, this remains held until the caller commits.
        result = await self.db.execute(select(Restaurant.restaurant_id).where(
            Restaurant.restaurant_id == self.restaurant_id).with_for_update())
        if result.scalar_one_or_none() is None:
            raise ValueError("Restaurant not found")
