"""SupplierService: tenant-scoped domain operations; callers own final commit."""

from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.supplier_repo import SupplierRepository
from app.repositories.ingredient_supplier_repo import IngredientSupplierRepository
from app.repositories.ingredients_repo import IngredientRepository
from app.utils.replenishment_policy import normalize_supplier_cadence_settings


class SupplierService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: int):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.supplier_repo = SupplierRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)

    def _serialize_supplier_cadence(self, supplier_mapping) -> dict:
        return {
            "review_period_days": getattr(supplier_mapping, "review_period_days", None),
            "order_schedule_anchor_date": getattr(supplier_mapping, "order_schedule_anchor_date", None),
            "order_schedule_type": getattr(supplier_mapping, "order_schedule_type", None),
            "allowed_order_days": getattr(supplier_mapping, "allowed_order_days", None),
            "allowed_delivery_days": getattr(
                supplier_mapping, "allowed_delivery_days", None
            ),
            "cadence_source": getattr(supplier_mapping, "cadence_source", None),
            "cadence_confidence_score": (
                float(supplier_mapping.cadence_confidence_score)
                if getattr(supplier_mapping, "cadence_confidence_score", None) is not None
                else None
            ),
        }

    async def get_ingredient_suppliers(self, ingredient_id: int) -> list:
        """
        Get all suppliers for a specific ingredient with pricing and pack details.
        """
        ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
        if not ingredient:
            return []

        suppliers = await self.ingredient_supplier_repo.get_all_by_ingredient_id(ingredient_id)

        result = []
        for s in suppliers:
            supplier_obj = await self.supplier_repo.get_by_id(s.supplier_id)
            supplier_name = supplier_obj.name if supplier_obj else f"Supplier {s.supplier_id}"

            result.append({
                "ingredient_supplier_id": s.ingredient_supplier_id,
                "supplier_id": s.supplier_id,
                "supplier_name": supplier_name,
                "ingredient_id": ingredient_id,
                "ingredient_name": ingredient.name,
                "unit": s.unit,
                "unit_price": float(s.cost_per_unit or 0),
                "pack_size": s.pack_size or 1,
                "pack_unit": s.unit,  # Use the supplier unit as pack unit
                "quantity_per_pack_item": float(s.quantity_per_pack_item or 1),
                "min_order_quantity": s.min_order_quantity or 0,
                "lead_time_days": s.lead_time_days or 0,
                "is_preferred": s.preferred or False,
                "supplier_priority": s.supplier_priority or 0,
                **self._serialize_supplier_cadence(s),
            })

        return result

    async def create_ingredient_supplier(self, supplier_id: int, create_data: dict) -> dict:
        try:
            create_data = self._offer_payload({**create_data, "supplier_id": supplier_id})
            await self._validate_offer_references(create_data)
            create_data.update(normalize_supplier_cadence_settings(create_data))

            async with self.db.begin_nested():
                created_ingredient_supplier = await self.ingredient_supplier_repo.create(create_data)
                if not created_ingredient_supplier:
                    return {"success": False, "message": "Failed to create ingredient-supplier relationship"}

            return {
                "success": True,
                "message": "Ingredient-supplier relationship created successfully",
                "data": created_ingredient_supplier,
            }

        except Exception as e:
            return {"success": False, "message": str(e)}

    async def create_supplier(self, create_data: dict) -> dict:
        try:
            create_data = self._supplier_payload(create_data)
            async with self.db.begin_nested():
                created_supplier = await self.supplier_repo.create(create_data)
                if not created_supplier:
                    return {"success": False, "message": "Failed to create supplier"}

            return {
                "success": True,
                "message": "Supplier created successfully",
                "data": created_supplier,
            }

        except Exception as e:
            return {"success": False, "message": str(e)}

    async def update_ingredient_supplier(
        self, ingredient_supplier_id: int, update_data: dict
    ) -> dict:
        try:
            update_data = self._offer_payload(update_data)
            await self._validate_offer_references(update_data)
            update_data.update(normalize_supplier_cadence_settings(update_data))
            async with self.db.begin_nested():
                updated_ing_sup = await self.ingredient_supplier_repo.update(
                    ingredient_supplier_id, update_data
                )
                if not updated_ing_sup:
                    return {
                        "success": False,
                        "message": "Ingredient-Supplier relationship not found",
                    }

            return {
                "success": True,
                "message": "Ingredient-supplier info updated successfully",
            }
        except Exception as e:
            return {"success": False, "message": str(e)}

    async def update_supplier(self, supplier_id: int, update_data: dict) -> dict:
        try:
            update_data = self._supplier_payload(update_data)
            async with self.db.begin_nested():
                updated_supplier = await self.supplier_repo.update(
                    supplier_id, update_data
                )
                if not updated_supplier:
                    return {"success": False, "message": "Supplier not found"}

            return {"success": True, "message": "Supplier updated successfully"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    async def view_supplier_info(self) -> List[dict]:
        """
        View suppliers, the ingredients they supply, and packaging/pricing info.
        """
        suppliers = await self.supplier_repo.get_all()
        ingredient_supplier_rows = (
            await self.ingredient_supplier_repo.get_all()
        )
        ingredient_map = {
            ing.ingredient_id: ing for ing in await self.ingredient_repo.get_all()
        }

        supplier_info = []

        for supplier in suppliers:
            supplier_ingredients = [
                row
                for row in ingredient_supplier_rows
                if row.supplier_id == supplier.supplier_id
            ]

            ingredient_details = []
            for rel in supplier_ingredients:
                ingredient = ingredient_map.get(rel.ingredient_id)
                if not ingredient:
                    continue

                ingredient_details.append(
                    {
                        "ingredient_supplier_id": rel.ingredient_supplier_id,
                        "ingredient_id": rel.ingredient_id,
                        "ingredient_name": ingredient.name,
                        "unit": rel.unit or ingredient.unit,
                        "cost_per_unit": float(rel.cost_per_unit),
                        "lead_time_days": rel.lead_time_days,
                        "spoilage_rate": float(rel.spoilage_rate or 0.0),
                        "shelf_life_days": rel.shelf_life_days,
                        "preferred": bool(rel.preferred),
                        "min_order_quantity": rel.min_order_quantity,
                        "supplier_priority": rel.supplier_priority,
                        "pack_size": rel.pack_size,
                        "quantity_per_pack_item": float(
                            rel.quantity_per_pack_item or 1.0
                        ),
                        **self._serialize_supplier_cadence(rel),
                    }
                )

            supplier_info.append(
                {
                    "supplier_id": supplier.supplier_id,
                    "name": supplier.name,
                    "type": supplier.type,
                    "region": supplier.region,
                    "contact_info": supplier.contact_info,
                    "rating": float(supplier.rating or 0),
                    "website": supplier.website,
                    "is_active": bool(supplier.is_active),
                    "supplier_feedback": supplier.supplier_feedback,
                    "contract_status": supplier.contract_status,
                    "contract_start_date": str(supplier.contract_start_date),
                    "contract_end_date": str(supplier.contract_end_date),
                    "ingredients": ingredient_details,
                }
            )

        return supplier_info

    async def view_ingredient_suppliers(self) -> List[dict]:
        """
        View all ingredients and their supplier packaging/options using repos.
        Returns a list of ingredients, each with all its supplier options and details.
        """

        ingredients = await self.ingredient_repo.get_all()
        ingredient_supplier_view = []

        for ingredient in ingredients:
            ingredient_suppliers = (
                await self.ingredient_supplier_repo.get_all_by_ingredient_id(
                    ingredient.ingredient_id
                )
            )

            supplier_data = []
            for ing_sup in ingredient_suppliers:
                supplier = await self.supplier_repo.get_by_id(ing_sup.supplier_id)
                if not supplier:
                    continue

                supplier_data.append(
                    {
                        "supplier_id": supplier.supplier_id,
                        "supplier_name": supplier.name,
                        "unit": ing_sup.unit,
                        "pack_size": ing_sup.pack_size,
                        "quantity_per_pack_item": float(
                            ing_sup.quantity_per_pack_item or 1.0
                        ),
                        "cost_per_unit": float(ing_sup.cost_per_unit or 0),
                        "lead_time_days": ing_sup.lead_time_days,
                        "shelf_life_days": ing_sup.shelf_life_days,
                        "spoilage_rate": float(ing_sup.spoilage_rate or 0),
                        "preferred": bool(ing_sup.preferred),
                        "min_order_quantity": ing_sup.min_order_quantity,
                        "supplier_priority": ing_sup.supplier_priority,
                        "ingredient_supplier_id": ing_sup.ingredient_supplier_id,
                        **self._serialize_supplier_cadence(ing_sup),
                    }
                )

            ingredient_supplier_view.append(
                {
                    "ingredient_id": ingredient.ingredient_id,
                    "ingredient_name": ingredient.name,
                    "unit": ingredient.unit,
                    "suppliers": supplier_data,
                }
            )

        return ingredient_supplier_view

    @staticmethod
    def _supplier_payload(data: dict) -> dict:
        allowed = {"name", "type", "region", "contact_info", "rating", "website", "is_active",
                   "supplier_feedback", "contract_status", "contract_start_date", "contract_end_date"}
        unknown = data.keys() - allowed
        if unknown:
            raise ValueError(f"Unsupported supplier fields: {', '.join(sorted(unknown))}")
        return dict(data)

    @staticmethod
    def _offer_payload(data: dict) -> dict:
        allowed = {"ingredient_id", "supplier_id", "cost_per_unit", "lead_time_days", "unit",
                   "review_period_days", "order_schedule_anchor_date", "order_schedule_type",
                   "allowed_order_days", "allowed_delivery_days", "cadence_source", "cadence_confidence_score",
                   "spoilage_rate", "shelf_life_days", "preferred", "min_order_quantity", "supplier_priority",
                   "pack_size", "quantity_per_pack_item", "is_active"}
        unknown = data.keys() - allowed
        if unknown:
            raise ValueError(f"Unsupported ingredient-supplier fields: {', '.join(sorted(unknown))}")
        return dict(data)

    async def _validate_offer_references(self, data: dict) -> None:
        if "ingredient_id" in data and await self.ingredient_repo.get_by_id(data["ingredient_id"]) is None:
            raise ValueError("Ingredient not found in this restaurant.")
        if "supplier_id" in data and await self.supplier_repo.get_by_id(data["supplier_id"]) is None:
            raise ValueError("Supplier not found in this restaurant.")
