"""Prep work scheduling and history; completion delegates to production."""
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.catalog.catalog_graph_repo import CatalogGraphRepository
from app.repositories.catalog.batch_recipes_repo import BatchRecipeRepository
from app.repositories.prep.prep_schedule_repo import PrepScheduleRepository
from app.repositories.inventory.inventory_lot_repo import InventoryLotRepository
from app.repositories.identity.employees_repo import EmployeeRepository
from app.schemas.prep.prep_dto import PrepLogResponse
from app.services.prep.production_service import PrepProductionService


class PrepScheduleService:
    def __init__(self, db: AsyncSession, restaurant_id: int, subscription_tier: str, employee_id: Optional[int]):
        self.catalog_graph = CatalogGraphRepository(db, restaurant_id)
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.batch_recipe_repo = BatchRecipeRepository(db, restaurant_id)
        self.prep_schedule_repo = PrepScheduleRepository(db, restaurant_id)
        self.inventory_lot_repo = InventoryLotRepository(db, restaurant_id)
        self.employee_repo = EmployeeRepository(db, restaurant_id)
        self.production = PrepProductionService(db, restaurant_id, subscription_tier, employee_id)

    async def get_prep_logs(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        status: Optional[str] = None,
        batch_recipe_id: Optional[int] = None,
    ) -> List[PrepLogResponse]:
        """
        Retrieve prep logs (completed prep schedules) with optional filters.
        Returns historical records of batch recipe preparations.
        """
        # Get all prep schedules
        all_preps = await self.prep_schedule_repo.get_all()

        # Apply filters
        filtered_preps = all_preps

        if start_date:
            filtered_preps = [p for p in filtered_preps if p.prep_date >= start_date]

        if end_date:
            filtered_preps = [p for p in filtered_preps if p.prep_date <= end_date]

        if status:
            filtered_preps = [p for p in filtered_preps if p.status == status]

        if batch_recipe_id:
            filtered_preps = [p for p in filtered_preps if p.batch_recipe_id == batch_recipe_id]

        # Build response with employee names
        logs = []
        for prep in filtered_preps:
            employee_name = None
            if prep.assigned_employee_id:
                employee = await self.employee_repo.get_by_id(prep.assigned_employee_id)
                if employee:
                    employee_name = employee.name

            # Get expiry date from inventory lot if prep is completed
            expiry_date = None
            if prep.status == "completed" and prep.batch_recipe_id:
                lot = await self.inventory_lot_repo.get_by_prep_id(prep.prep_id)
                if lot and lot.spoilage_expected_date:
                    expiry_date = lot.spoilage_expected_date

            logs.append(PrepLogResponse(
                prep_id=prep.prep_id,
                batch_recipe_id=prep.batch_recipe_id,
                batch_recipe_name=prep.batch_recipe.name if prep.batch_recipe else "Unknown",
                prep_date=prep.prep_date,
                quantity_needed=prep.quantity_needed or 0,
                quantity_prepped=prep.quantity_prepped,
                prep_batch_count=prep.prep_batch_count,
                prep_time_minutes_estimated=prep.prep_time_minutes_estimated,
                prep_time_minutes_actual=prep.prep_time_minutes_actual,
                assigned_employee_id=prep.assigned_employee_id,
                assigned_employee_name=employee_name,
                status=prep.status,
                created_at=prep.created_at.isoformat() if prep.created_at else None,
                expiry_date=expiry_date,
            ))

        # Sort by prep_date descending (most recent first)
        logs.sort(key=lambda x: x.prep_date, reverse=True)

        return logs

    async def get_prep_schedule(self, prep_date: Optional[date] = None) -> List[Dict]:
        """Get prep schedule with batch recipe names."""
        all_preps = await self.prep_schedule_repo.get_all()

        if prep_date:
            all_preps = [p for p in all_preps if p.prep_date == prep_date]

        return [
            {
                "prep_id": prep.prep_id,
                "batch_recipe_id": prep.batch_recipe_id,
                "batch_recipe_name": (prep.batch_recipe.name if prep.batch_recipe else None),
                "prep_date": str(prep.prep_date),
                "quantity_needed": float(prep.quantity_needed or 0),
                "quantity_prepped": float(prep.quantity_prepped or 0),
                "prep_batch_count": prep.prep_batch_count,
                "estimated_time": prep.prep_time_minutes_estimated,
                "actual_time": prep.prep_time_minutes_actual,
                "status": prep.status,
            }
            for prep in all_preps
        ]

    async def create_prep_schedule(self, prep_data: dict) -> dict:
        async with self.db.begin_nested():
            await self.catalog_graph.lock_tenant()
            prep_data = {key: value for key, value in prep_data.items() if key in {
                "batch_recipe_id", "prep_date", "quantity_needed", "prep_batch_count",
                "prep_time_minutes_estimated", "assigned_employee_id"}}
            batch = await self.batch_recipe_repo.get_by_id(prep_data['batch_recipe_id'], for_update=True)
            if not batch or not batch.is_active:
                raise ValueError('Active batch recipe not found')
            if prep_data.get('assigned_employee_id') is not None and not await self.employee_repo.get_by_id(prep_data['assigned_employee_id']):
                raise ValueError('Assigned employee not found for this restaurant')
            quantity = Decimal(str(prep_data['quantity_needed']))
            output = Decimal(str(batch.yield_quantity or 0))
            if not quantity.is_finite() or quantity <= 0 or not output.is_finite() or output <= 0:
                raise ValueError('Planned quantity and batch yield must be finite and positive')
            count = Decimal(str(quantity / output if prep_data.get('prep_batch_count') is None else prep_data['prep_batch_count']))
            if not count.is_finite() or count <= 0:
                raise ValueError('Planned batch count must be finite and positive')
            prep_data['quantity_needed'], prep_data['prep_batch_count'] = quantity, count
            prep_data['prep_date'] = date.fromisoformat(prep_data['prep_date']) if isinstance(prep_data['prep_date'], str) else prep_data['prep_date']
            prep_data['status'] = 'scheduled'

            # Create prep schedule using repo method
            prep = await self.prep_schedule_repo.create(prep_data)

            return {
                "prep_id": prep.prep_id,
                "batch_recipe_id": prep.batch_recipe_id,
                "prep_date": str(prep.prep_date),
                "quantity_needed": float(prep.quantity_needed or 0),
                "prep_batch_count": prep.prep_batch_count,
                "estimated_time": prep.prep_time_minutes_estimated,
                "assigned_employee_id": prep.assigned_employee_id,
                "status": prep.status,
                "message": "Prep schedule created successfully.",
            }

    async def delete_prep_schedule(self, prep_id: int) -> dict:
        async with self.db.begin_nested():
            await self.catalog_graph.lock_tenant()
            prep = await self._locked_prep(prep_id)
            if prep.status == "completed":
                raise ValueError("Completed production requires an explicit correction; it cannot be deleted")
            success = await self.prep_schedule_repo.delete(prep_id, for_update=True)

            if not success:
                raise ValueError(f"Prep schedule with ID {prep_id} not found.")

            return {
                "prep_id": prep_id,
                "message": "Prep schedule deleted successfully."
            }

    async def update_prep_schedule(self, prep_id: int, status: str,
                                   prep_time_minutes_actual=None, prep_batch_count=None) -> dict:
        async with self.db.begin_nested():
            await self.catalog_graph.lock_tenant()
            prep = await self._locked_prep(prep_id)
            status = status or prep.status
            if status not in {"scheduled", "in_progress", "completed", "cancelled"}:
                raise ValueError("Unsupported prep status")
            if prep_batch_count is not None and (not Decimal(str(prep_batch_count)).is_finite() or Decimal(str(prep_batch_count)) <= 0):
                raise ValueError("Batch count must be finite and positive")
            if prep.status == "completed":
                if status != "completed" or (prep_batch_count is not None and
                        Decimal(str(prep_batch_count)) != prep.prep_batch_count):
                    raise ValueError("Completed production requires an explicit correction; it cannot be reopened")
            else:
                if prep_batch_count is not None:
                    prep.prep_batch_count = Decimal(str(prep_batch_count))
                if prep_time_minutes_actual is not None:
                    prep.prep_time_minutes_actual = prep_time_minutes_actual
                if status != "completed":
                    prep.status = status
            inventory_update = await self.production.finalize_batch_recipe_production(prep_id) if status == "completed" else None
            await self.db.flush()
            return {"prep_id": prep.prep_id, "status": prep.status,
                    "prep_time_minutes_actual": prep.prep_time_minutes_actual,
                    "prep_batch_count": prep.prep_batch_count,
                    "quantity_prepped": prep.quantity_prepped,
                    "inventory_update": inventory_update,
                    "message": "Prep schedule updated successfully."}

    async def _locked_prep(self, prep_id):
        prep = await self.prep_schedule_repo.get_by_id(prep_id, for_update=True)
        if not prep:
            raise ValueError(f"Prep {prep_id} not found")
        return prep
