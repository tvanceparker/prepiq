"""Read-only waste reports. Movement reads, valuation and aggregation have separate owners."""

from datetime import date, timedelta
from fastapi import HTTPException
from app.repositories.reporting.waste_reporting_repo import WasteReportingRepository
from app.services.reporting.costing import CurrentOfferWasteValuation
from app.services.reporting.waste_summary import build_waste_summary
from app.utils.logger_helpers import log_method


class WasteAnalyticsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.repo = WasteReportingRepository(db, restaurant_id)
        self.valuation = CurrentOfferWasteValuation(db, restaurant_id)

    @log_method()
    async def get_summary(self, start_date=None, end_date=None):
        start_date = start_date or date.today() - timedelta(days=30)
        end_date = end_date or date.today()
        if start_date > end_date:
            raise HTTPException(400, "start_date must be on or before end_date")
        movements = await self.repo.movements(start_date, end_date)
        lots = await self.repo.lots_for_movements(movements)
        costs = await self.valuation.for_movements(movements, lots)
        labels = await self.repo.ingredient_labels(movements)
        batch_labels = await self.repo.batch_labels(lots)
        keys = {}
        for movement in movements:
            lot = lots.get(movement.lot_id)
            if (
                lot
                and lot.inventory_id == movement.inventory_id
                and lot.batch_recipe_id is not None
            ):
                key = f"batch:{lot.batch_recipe_id}"
                keys[movement.usage_id] = key
                labels[key] = batch_labels.get(lot.batch_recipe_id, "Prepared stock")
        return build_waste_summary(movements, costs, labels, start_date, end_date, keys)
