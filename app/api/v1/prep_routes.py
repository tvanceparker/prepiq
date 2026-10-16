from app.services.prep.schedule_service import PrepScheduleService
from app.services.prep.planning_service import PrepPlanningService
from app.services.catalog.batch_recipe_service import BatchRecipeService
from app.services.catalog.ingredient_service import IngredientService
from app.api.dependencies import get_prep_schedule_service, get_prep_planning_service, get_batch_recipe_service, get_ingredient_service
from app.api.dependencies import get_inventory_waste_service
from app.services.inventory.waste_service import InventoryWasteService
# app/api/v1/prep_routes.py

from fastapi import APIRouter, Depends, HTTPException, Query, Path
from app.schemas.catalog.batch_recipe_dto import BatchRecipeArchiveResponseDTO, BatchRecipeUpdateRequest, CreateBatchRecipeRequest
from app.schemas.prep.prep_dto import PrepScheduleUpdate, PrepScheduleCreate, PrepLogResponse
from app.schemas.inventory.waste_dto import WasteLogResponse, CreateWasteLogRequest
from typing import Dict, List, Optional
from datetime import date

router = APIRouter(prefix="/prep", tags=["Prep"])


def _status_for_value_error(detail: str) -> int:
    return 404 if "not found" in detail.lower() else 400


@router.get("/logs", response_model=List[PrepLogResponse])
async def get_prep_logs(
    start_date: Optional[date] = Query(None, description="Filter logs from this date onwards"),
    end_date: Optional[date] = Query(None, description="Filter logs up to this date"),
    status: Optional[str] = Query(None, description="Filter by status (completed, in_progress, etc.)"),
    batch_recipe_id: Optional[int] = Query(None, description="Filter by batch recipe ID"),
    prep_schedule_service: PrepScheduleService = Depends(get_prep_schedule_service),
):
    """Get prep logs (historical prep schedule records) with optional filters."""
    return await prep_schedule_service.get_prep_logs(
        start_date=start_date,
        end_date=end_date,
        status=status,
        batch_recipe_id=batch_recipe_id,
    )


@router.get("/waste-logs", response_model=List[WasteLogResponse])
async def get_waste_logs(
    start_date: Optional[date] = Query(None, description="Filter from this date onwards"),
    end_date: Optional[date] = Query(None, description="Filter up to this date"),
    waste_type: Optional[str] = Query(None, description="Filter by waste or spoilage"),
    waste_service: InventoryWasteService = Depends(get_inventory_waste_service),
):
    """Get waste and spoilage logs with optional filters."""
    return await waste_service.get_waste_logs(
        start_date=start_date,
        end_date=end_date,
        waste_type=waste_type,
    )


@router.post("/waste-logs")
async def create_waste_log(
    data: CreateWasteLogRequest,
    waste_service: InventoryWasteService = Depends(get_inventory_waste_service),
):
    """Manually log waste or spoilage."""
    try:
        return await waste_service.create_waste_log(
            ingredient_id=data.ingredient_id,
            batch_recipe_id=data.batch_recipe_id,
            quantity_wasted=data.quantity_wasted,
            request_key=data.request_key,
            unit=data.unit,
            waste_type=data.waste_type,
            reason=data.reason,
            notes=data.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/recommendations")
async def get_prep_recommendations(prep_planning_service: PrepPlanningService = Depends(get_prep_planning_service)):
    """Net prep needs from the same persisted material plan used for purchasing."""
    try:
        return await prep_planning_service.get_prep_recommendations()
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get("/schedule", response_model=List[Dict])
async def get_prep_schedule(
    prep_date: Optional[date] = Query(None, description="Optional date to filter schedule"),
    prep_schedule_service: PrepScheduleService = Depends(get_prep_schedule_service),
):
    return await prep_schedule_service.get_prep_schedule(prep_date=prep_date)

@router.post("/schedule")
async def create_prep_schedule(
    prep_data: PrepScheduleCreate,
    prep_schedule_service: PrepScheduleService = Depends(get_prep_schedule_service),
):
    try:
        created = await prep_schedule_service.create_prep_schedule(prep_data.model_dump(exclude_none=True))
        return created
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete("/schedule/{prep_id}")
async def delete_prep_schedule(
    prep_id: int = Path(..., description="ID of the prep schedule to delete"),
    prep_schedule_service: PrepScheduleService = Depends(get_prep_schedule_service),
):
    try:
        result = await prep_schedule_service.delete_prep_schedule(prep_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to delete prep schedule")

@router.post("/batch_recipes/create")
async def create_batch_recipe(
    data: CreateBatchRecipeRequest,
    batch_recipe_service: BatchRecipeService = Depends(get_batch_recipe_service),
):
    try:
        return await batch_recipe_service.create_batch_recipe(
            name=data.name,
            description=data.description,
            yield_quantity=data.yield_quantity,
            yield_unit=data.yield_unit,
            estimated_prep_time_minutes=data.estimated_prep_time_minutes,
            shelf_life_days=data.shelf_life_days,
            ingredients=[ing.model_dump() for ing in data.ingredients],
        )
    except ValueError as error:
        raise HTTPException(
            status_code=_status_for_value_error(str(error)),
            detail=str(error),
        )
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {error}")


@router.get("/view_batch_recipes")
async def view_batch_recipes(batch_recipe_service: BatchRecipeService = Depends(get_batch_recipe_service)):
    return await batch_recipe_service.view_batch_recipes()


@router.get("/get_ingredients")
async def get_ingredients(ingredient_service: IngredientService = Depends(get_ingredient_service)):
    return await ingredient_service.get_ingredients()


@router.patch("/schedule/{prep_id}")
async def update_prep_schedule(
    prep_id: int = Path(..., description="ID of the prep schedule to update"),
    update_data: PrepScheduleUpdate = ...,
    prep_schedule_service: PrepScheduleService = Depends(get_prep_schedule_service),
):
    try:
        # Call service method
        updated = await prep_schedule_service.update_prep_schedule(
            prep_id=prep_id,
            status=update_data.status,
            prep_time_minutes_actual=update_data.prep_time_minutes_actual,
            prep_batch_count=update_data.prep_batch_count,
        )

        response = {
            "prep_id": updated["prep_id"],
            "status": updated["status"],
            "prep_time_minutes_actual": updated.get("prep_time_minutes_actual"),
            "prep_batch_count": updated.get("prep_batch_count"),
            "quantity_prepped": updated.get("quantity_prepped"),
            "message": updated.get("message", "Prep schedule updated successfully."),
        }

        # If there's inventory/ingredient deduction info, include it
        if "inventory_update" in updated:
            response["inventory_update"] = updated["inventory_update"]

        return response

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to update prep schedule")


@router.patch("/batch_recipes/{batch_recipe_id}")
async def update_batch_recipe(
    batch_recipe_id: int,
    payload: BatchRecipeUpdateRequest,
    batch_recipe_service: BatchRecipeService = Depends(get_batch_recipe_service),
):
    try:
        await batch_recipe_service.update_batch_recipe(
            batch_recipe_id=batch_recipe_id,
            name=payload.name,
            description=payload.description,
            yield_quantity=payload.yield_quantity,
            yield_unit=payload.yield_unit,
            estimated_prep_time_minutes=payload.estimated_prep_time_minutes,
            shelf_life_days=payload.shelf_life_days,
            ingredients=(
                [ing.model_dump() for ing in payload.ingredients]
                if payload.ingredients is not None
                else None
            ),
        )
        return {"detail": f"Batch recipe {batch_recipe_id} updated successfully."}
    except ValueError as error:
        raise HTTPException(
            status_code=_status_for_value_error(str(error)),
            detail=str(error),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")


@router.get("/batch_recipes/{batch_recipe_id}/usage")
async def get_batch_recipe_usage(
    batch_recipe_id: int,
    batch_recipe_service: BatchRecipeService = Depends(get_batch_recipe_service),
):
    try:
        return await batch_recipe_service.get_batch_recipe_usage(batch_recipe_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.delete(
    "/batch_recipes/{batch_recipe_id}",
    response_model=BatchRecipeArchiveResponseDTO,
)
async def delete_batch_recipe(
    batch_recipe_id: int,
    batch_recipe_service: BatchRecipeService = Depends(get_batch_recipe_service),
):
    try:
        return await batch_recipe_service.delete_batch_recipe(batch_recipe_id)
    except ValueError as error:
        detail = str(error)
        raise HTTPException(status_code=_status_for_value_error(detail), detail=detail)
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {error}")

