"""Tenant-owned price and recipe reads. Reporting never repairs catalog or stock."""

from sqlalchemy import and_, func, or_, select
from app.repositories.base_repository import BaseRepository
from app.db.models.ingredients_orm import Ingredient
from app.db.models.ingredient_supplier_orm import IngredientSupplier
from app.db.models.supplier_orm import Supplier
from app.db.models.menu_items_orm import MenuItem
from app.db.models.menu_item_recipes_orm import MenuItemRecipe
from app.db.models.recipes_orm import Recipe
from app.db.models.recipe_ingredients_orm import RecipeIngredient
from app.db.models.batch_recipes_orm import BatchRecipe
from app.db.models.batch_recipe_ingredients_orm import BatchRecipeIngredient
from app.db.models.menu_item_batch_usage_orm import MenuItemBatchUsage
from app.db.models.purchase_orders_orm import PurchaseOrder
from app.db.models.purchase_order_items_orm import PurchaseOrderItem


class ReportingCostRepository(BaseRepository):
    def __init__(self, db, restaurant_id):
        super().__init__(
            db, IngredientSupplier, restaurant_id, pk_field="ingredient_supplier_id"
        )

    async def offers(self, *, active_only=False, ingredient_ids=None):
        query = (
            select(IngredientSupplier)
            .join(
                Ingredient, Ingredient.ingredient_id == IngredientSupplier.ingredient_id
            )
            .join(Supplier, Supplier.supplier_id == IngredientSupplier.supplier_id)
            .where(
                IngredientSupplier.restaurant_id == self.restaurant_id,
                Ingredient.restaurant_id == self.restaurant_id,
                Supplier.restaurant_id == self.restaurant_id,
            )
            .order_by(IngredientSupplier.ingredient_supplier_id)
        )
        if active_only:
            query = query.where(IngredientSupplier.is_active.is_(True))
        if ingredient_ids is not None:
            query = query.where(IngredientSupplier.ingredient_id.in_(ingredient_ids))
        return (await self.db.scalars(query)).all()

    async def recipe_components(self, recipe_ids=None):
        # Polymorphic references must be checked in the matching namespace.
        raw = and_(
            RecipeIngredient.ingredient_type == "ingredient",
            RecipeIngredient.reference_id.in_(
                select(Ingredient.ingredient_id).where(
                    Ingredient.restaurant_id == self.restaurant_id
                )
            ),
        )
        batch = and_(
            RecipeIngredient.ingredient_type == "batch",
            RecipeIngredient.reference_id.in_(
                select(BatchRecipe.batch_recipe_id).where(
                    BatchRecipe.restaurant_id == self.restaurant_id
                )
            ),
        )
        query = (
            select(RecipeIngredient)
            .join(Recipe, Recipe.recipe_id == RecipeIngredient.recipe_id)
            .where(
                RecipeIngredient.restaurant_id == self.restaurant_id,
                Recipe.restaurant_id == self.restaurant_id,
                or_(raw, batch),
            )
        )
        if recipe_ids is not None:
            query = query.where(RecipeIngredient.recipe_id.in_(recipe_ids))
        return (await self.db.scalars(query)).all()

    async def menu_recipes(self, menu_item_ids=None):
        query = (
            select(MenuItemRecipe)
            .join(MenuItem, MenuItem.menu_item_id == MenuItemRecipe.menu_item_id)
            .join(Recipe, Recipe.recipe_id == MenuItemRecipe.recipe_id)
            .where(
                MenuItemRecipe.restaurant_id == self.restaurant_id,
                MenuItem.restaurant_id == self.restaurant_id,
                Recipe.restaurant_id == self.restaurant_id,
            )
        )
        if menu_item_ids is not None:
            query = query.where(MenuItemRecipe.menu_item_id.in_(menu_item_ids))
        return (await self.db.scalars(query)).all()

    async def direct_batch_components(self):
        query = (
            select(BatchRecipeIngredient)
            .join(
                BatchRecipe,
                BatchRecipe.batch_recipe_id == BatchRecipeIngredient.batch_recipe_id,
            )
            .join(
                Ingredient,
                Ingredient.ingredient_id == BatchRecipeIngredient.reference_id,
            )
            .where(
                BatchRecipeIngredient.restaurant_id == self.restaurant_id,
                BatchRecipe.restaurant_id == self.restaurant_id,
                Ingredient.restaurant_id == self.restaurant_id,
                BatchRecipeIngredient.ingredient_type == "ingredient",
            )
        )
        return (await self.db.scalars(query)).all()

    async def menu_batches(self):
        query = (
            select(MenuItemBatchUsage)
            .join(MenuItem, MenuItem.menu_item_id == MenuItemBatchUsage.menu_item_id)
            .join(
                BatchRecipe,
                BatchRecipe.batch_recipe_id == MenuItemBatchUsage.batch_recipe_id,
            )
            .where(
                MenuItemBatchUsage.restaurant_id == self.restaurant_id,
                MenuItem.restaurant_id == self.restaurant_id,
                BatchRecipe.restaurant_id == self.restaurant_id,
            )
        )
        return (await self.db.scalars(query)).all()

    async def latest_purchase_prices(self):
        bucket = func.coalesce(
            PurchaseOrder.actual_delivery_date, PurchaseOrder.order_date
        )
        ranked = (
            select(
                PurchaseOrderItem.ingredient_id,
                PurchaseOrderItem.unit_price,
                PurchaseOrderItem.total_item_price,
                PurchaseOrderItem.quantity_ordered,
                func.row_number()
                .over(
                    partition_by=PurchaseOrderItem.ingredient_id,
                    order_by=(
                        bucket.desc(),
                        PurchaseOrder.order_id.desc(),
                        PurchaseOrderItem.order_item_id.desc(),
                    ),
                )
                .label("rank"),
            )
            .join(PurchaseOrder, PurchaseOrder.order_id == PurchaseOrderItem.order_id)
            .join(
                Ingredient, Ingredient.ingredient_id == PurchaseOrderItem.ingredient_id
            )
            .where(
                PurchaseOrderItem.restaurant_id == self.restaurant_id,
                PurchaseOrder.restaurant_id == self.restaurant_id,
                Ingredient.restaurant_id == self.restaurant_id,
                or_(
                    PurchaseOrder.supplier_id.is_(None),
                    PurchaseOrder.supplier_id.in_(
                        select(Supplier.supplier_id).where(
                            Supplier.restaurant_id == self.restaurant_id
                        )
                    ),
                ),
            )
            .subquery()
        )
        return (
            (await self.db.execute(select(ranked).where(ranked.c.rank == 1)))
            .mappings()
            .all()
        )

    async def purchase_spend(
        self, start_date, end_date, ingredient_ids=None, supplier_ids=None
    ):
        bucket = func.coalesce(
            PurchaseOrder.actual_delivery_date, PurchaseOrder.order_date
        )
        query = (
            select(
                PurchaseOrderItem.ingredient_id,
                Ingredient.name.label("ingredient_name"),
                Supplier.supplier_id,
                Supplier.name.label("supplier_name"),
                PurchaseOrderItem.unit,
                PurchaseOrderItem.quantity_ordered,
                PurchaseOrderItem.unit_price,
                PurchaseOrderItem.total_item_price,
                bucket.label("bucket_date"),
            )
            .join(PurchaseOrder, PurchaseOrder.order_id == PurchaseOrderItem.order_id)
            .join(
                Ingredient, Ingredient.ingredient_id == PurchaseOrderItem.ingredient_id
            )
            .join(Supplier, Supplier.supplier_id == PurchaseOrder.supplier_id)
            .where(
                PurchaseOrderItem.restaurant_id == self.restaurant_id,
                PurchaseOrder.restaurant_id == self.restaurant_id,
                Ingredient.restaurant_id == self.restaurant_id,
                Supplier.restaurant_id == self.restaurant_id,
                bucket >= start_date,
                bucket <= end_date,
            )
            .order_by(PurchaseOrder.order_id, PurchaseOrderItem.order_item_id)
        )
        if ingredient_ids:
            query = query.where(PurchaseOrderItem.ingredient_id.in_(ingredient_ids))
        if supplier_ids:
            query = query.where(Supplier.supplier_id.in_(supplier_ids))
        return (await self.db.execute(query)).mappings().all()
