"""Named report estimates, preserving distinct price selection and quantity contracts.

No conversion, recipe portion scaling or batch-yield normalization is implied here.
These are the existing report definitions, not acquisition-cost accounting.
"""

from collections import defaultdict
from decimal import Decimal
from app.repositories.reporting.reporting_cost_repo import ReportingCostRepository


def current_recipe_price(offers):
    """First preferred active offer, with the legacy zero-to-first-offer fallback."""
    price = next(
        (Decimal(str(o.cost_per_unit or 0)) for o in offers if o.preferred), Decimal(0)
    )
    return price or (
        Decimal(str(offers[0].cost_per_unit or 0)) if offers else Decimal(0)
    )


def preferred_offer(offers):
    """Waste/stock policy: preferred, then lowest non-null priority, then offer ID."""
    return min(
        offers,
        key=lambda o: (
            not o.preferred,
            o.supplier_priority is None,
            o.supplier_priority or 0,
            o.ingredient_supplier_id,
        ),
        default=None,
    )


def latest_purchase_prices(rows, offers):
    """Latest PO unit price (including zero), then the distinct legacy fallback.

    Inactive supplier offers remain eligible in this policy. Preferred and negative
    priority offers replace earlier offers; ordinary positive priorities do not.
    """
    prices = {}
    for offer in offers:
        if (
            offer.ingredient_id not in prices
            or offer.preferred
            or (offer.supplier_priority or 0) < 0
        ):
            prices[offer.ingredient_id] = float(offer.cost_per_unit or 0)
    for row in rows:
        quantity = float(row["quantity_ordered"] or 0)
        if row["unit_price"] is not None:
            prices[row["ingredient_id"]] = float(row["unit_price"])
        elif row["total_item_price"] is not None and quantity:
            prices[row["ingredient_id"]] = float(row["total_item_price"]) / quantity
    return prices


class CurrentSupplierRecipeValuation:
    def __init__(self, db, restaurant_id):
        self.repo = ReportingCostRepository(db, restaurant_id)

    async def for_menu_items(self, menu_item_ids):
        """Batch-price direct raw recipe components; prepared components are excluded."""
        if not menu_item_ids:
            return {}
        links = await self.repo.menu_recipes(menu_item_ids)
        components = await self.repo.recipe_components(
            list({link.recipe_id for link in links})
        )
        offers_by_ingredient = defaultdict(list)
        for offer in await self.repo.offers(
            active_only=True,
            ingredient_ids=list(
                {
                    c.reference_id
                    for c in components
                    if c.ingredient_type == "ingredient"
                }
            ),
        ):
            offers_by_ingredient[offer.ingredient_id].append(offer)
        recipe_costs = defaultdict(lambda: Decimal(0))
        for component in components:
            if component.ingredient_type == "ingredient":
                # Retain the previous repository's first-100-offers limit.
                offers = offers_by_ingredient[component.reference_id][:100]
                recipe_costs[component.recipe_id] += Decimal(
                    str(component.quantity_used or 0)
                ) * current_recipe_price(offers)
        costs = dict.fromkeys(menu_item_ids, Decimal(0))
        for link in links:
            costs[link.menu_item_id] += recipe_costs[link.recipe_id]
        return costs


class CurrentOfferWasteValuation:
    """Current lot-offer estimate, falling back to current preferred raw offer."""

    def __init__(self, db, restaurant_id):
        self.repo = ReportingCostRepository(db, restaurant_id)

    async def for_movements(self, movements, lots):
        offers = await self.repo.offers(
            active_only=True,
            ingredient_ids=list(
                {m.ingredient_id for m in movements if m.ingredient_id is not None}
            ),
        )
        by_id = {o.ingredient_supplier_id: o for o in offers}
        by_ingredient = defaultdict(list)
        for offer in offers:
            by_ingredient[offer.ingredient_id].append(offer)
        costs = {}
        for movement in movements:
            lot = lots.get(movement.lot_id)
            if lot and lot.inventory_id != movement.inventory_id:
                lot = None
            # Prepared stock has no raw supplier valuation. Never price a colliding ID.
            if lot and lot.batch_recipe_id is not None:
                costs[movement.usage_id] = 0.0
                continue
            offer = by_id.get(lot.ingredient_supplier_id) if lot else None
            if offer and offer.ingredient_id != movement.ingredient_id:
                offer = None
            if offer is None:
                offer = preferred_offer(by_ingredient[movement.ingredient_id])
            costs[movement.usage_id] = (
                float(movement.used_quantity or 0) * float(offer.cost_per_unit or 0)
                if offer
                else 0.0
            )
        return costs
