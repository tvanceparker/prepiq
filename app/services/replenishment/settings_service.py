"""Field-specific policy and supplier cadence writes in the caller's transaction."""

from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.purchasing.ingredient_supplier_repo import IngredientSupplierRepository
from app.services.replenishment.policy import (
    normalize_ingredient_policy_settings,
    normalize_supplier_cadence_settings,
)
from app.utils.logger_helpers import log_method

INGREDIENT_POLICY_FIELDS = frozenset(
    {
        "policy_type",
        "policy_assignment_mode",
        "target_service_level",
        "service_level_z",
        "policy_override_reason",
    }
)
SUPPLIER_CADENCE_FIELDS = frozenset(
    {
        "review_period_days",
        "order_schedule_anchor_date",
        "order_schedule_type",
        "allowed_order_days",
        "allowed_delivery_days",
        "cadence_source",
        "cadence_confidence_score",
    }
)


def settings_payload(data, allowed):
    unknown = data.keys() - allowed
    if unknown:
        raise ValueError(
            f"Unsupported replenishment fields: {', '.join(sorted(unknown))}"
        )
    return dict(data)


class ReplenishmentSettingsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)

    @log_method("Update Ingredient Replenishment Policy")
    async def update_ingredient_policy(self, ingredient_id, settings):
        settings = settings_payload(settings, INGREDIENT_POLICY_FIELDS)
        async with self.db.begin_nested():
            ingredient = await self.ingredient_repo.get_by_id(
                ingredient_id, for_update=True
            )
            if ingredient is None or not ingredient.is_active:
                raise ValueError("Active ingredient not found in this restaurant.")
            if not settings:
                return ingredient
            context = {
                key: getattr(ingredient, key) for key in INGREDIENT_POLICY_FIELDS
            }
            validated = normalize_ingredient_policy_settings({**context, **settings})
            normalized = {key: validated[key] for key in settings}
            return await self.ingredient_repo.update(
                ingredient_id, normalized, for_update=True
            )

    @log_method("Update Supplier Replenishment Cadence")
    async def update_supplier_cadence(self, offer_id, settings):
        settings = settings_payload(settings, SUPPLIER_CADENCE_FIELDS)
        async with self.db.begin_nested():
            offer = await self.ingredient_supplier_repo.get_by_id(offer_id)
            if offer is None:
                raise ValueError("Supplier offer not found in this restaurant.")
            # Lock the ingredient before its child offer, matching mixed catalog writes.
            ingredient = await self.ingredient_repo.get_by_id(
                offer.ingredient_id, for_update=True
            )
            offer = await self.ingredient_supplier_repo.get_by_id(
                offer_id, for_update=True
            )
            if (
                ingredient is None
                or not ingredient.is_active
                or offer is None
                or not offer.is_active
            ):
                raise ValueError("Active ingredient and supplier offer required.")
            if offer.ingredient_id != ingredient.ingredient_id:
                raise ValueError(
                    "Supplier offer changed ingredients; retry the update."
                )
            if not settings:
                return offer
            context = {key: getattr(offer, key) for key in SUPPLIER_CADENCE_FIELDS}
            validated = normalize_supplier_cadence_settings({**context, **settings})
            normalized = {key: validated[key] for key in settings}
            return await self.ingredient_supplier_repo.update(
                offer_id, normalized, for_update=True
            )
