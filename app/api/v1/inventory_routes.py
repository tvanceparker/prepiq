
from app.services.inventory.query_service import InventoryQueryService
from app.services.inventory.adjustment_service import InventoryAdjustmentService
from app.services.inventory.discrepancy_service import InventoryDiscrepancyService
from app.api.dependencies import get_inventory_query_service, get_inventory_adjustment_service, get_inventory_discrepancy_service


# app/api/v1/inventory_routes.py

from fastapi import APIRouter, Depends, HTTPException, status, Query
from app.services.replenishment.preview_service import ReplenishmentPreviewService
from app.services.replenishment.stock_watch_service import StockWatchService
from app.services.replenishment.material_forecast import MaterialForecastReader
from app.services.purchasing.suggestion_order_service import SuggestionOrderService
from app.api.dependencies import get_replenishment_preview_service, get_stock_watch_service, get_material_forecast_reader, get_suggestion_order_service
from app.schemas.inventory.inventory_dto import InventoryAdjustmentIn, InventoryAdjustmentResultDTO, InventoryDTO, InventoryDetailsDTO, InventorySetCurrentStockIn
from app.schemas.inventory.inventory_dto import StockMovementItem, InventoryDeductionDiscrepancyDTO, InventoryDiscrepancyHistoryItemDTO, LastEodDateDTO, IngredientStockLevelDTO
from app.schemas.purchasing.purchasing_dto import PurchaseOrderCreateResultDTO
from app.schemas.replenishment.replenishment_dto import POSuggestionsResponseDTO, CreatePOsFromSuggestionsRequestDTO
from typing import List

router = APIRouter(prefix="/inventory", tags=["Inventory"])
# --- Purchase Orders ---


@router.post("/purchase_orders/generate-suggestions", response_model=POSuggestionsResponseDTO)
async def generate_po_suggestions(
    horizon_days: int = Query(7, ge=1, le=90, description="Number of days to forecast"),
    use_cached_forecast: bool = Query(True, description="Use cached forecast from last EOD or run fresh"),
    inventory_service: ReplenishmentPreviewService = Depends(get_replenishment_preview_service),
):
    """
    Generate purchase order suggestions based on forecast data.
    Returns preview grouped by supplier - not persisted until create-from-suggestions is called.
    
    - use_cached_forecast=True: Uses existing forecast from last EOD run (faster)
    - use_cached_forecast=False: Runs fresh forecast pipeline (slower but more accurate)
    """
    try:
        return await inventory_service.generate_purchase_order_suggestions(
            horizon_days=horizon_days,
            use_cached_forecast=use_cached_forecast,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating suggestions: {str(e)}")

@router.post("/purchase_orders/create-from-suggestions", response_model=List[PurchaseOrderCreateResultDTO])
async def create_pos_from_suggestions(
    payload: CreatePOsFromSuggestionsRequestDTO,
    inventory_service: SuggestionOrderService = Depends(get_suggestion_order_service),
):
    """
    Create purchase orders from generated suggestions.
    Groups items by supplier and creates one PO per supplier with status='cart'.
    
    Expected payload:
    {
        "suggestions": [...],  // Flat list of suggestion items
        "notes": "Optional notes"
    }
    """
    suggestions = [item.model_dump() for item in payload.suggestions]
    notes = payload.notes
    
    if not suggestions:
        raise HTTPException(status_code=400, detail="No suggestions provided")
    
    try:
        return await inventory_service.create_purchase_orders_from_suggestions(
            suggestions=suggestions,
            notes=notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating orders: {str(e)}")


@router.get("/ingredients/stock-levels", response_model=List[IngredientStockLevelDTO])
async def get_ingredients_stock_levels(
    inventory_service: StockWatchService = Depends(get_stock_watch_service),
):
    """
    Get all ingredients with current stock levels and reorder status.
    Returns status: 'critical', 'low', 'warning', or 'ok'.
    """
    return await inventory_service.get_ingredients_with_stock_levels()


@router.get("/deduction-discrepancies", response_model=List[InventoryDeductionDiscrepancyDTO])
async def get_inventory_deduction_discrepancies(
    inventory_service: InventoryDiscrepancyService = Depends(get_inventory_discrepancy_service),
):
    """
    List open inventory deduction failures for review in the inventory workspace.
    """
    return await inventory_service.get_inventory_deduction_discrepancies()


@router.get("/discrepancy-history", response_model=List[InventoryDiscrepancyHistoryItemDTO])
async def get_inventory_discrepancy_history(
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    ingredient_id: int = Query(None, description="Ingredient ID (optional)"),
    inventory_service: InventoryDiscrepancyService = Depends(get_inventory_discrepancy_service),
):
    """
    List discrepancy and recovery history for the inventory workspace.
    """
    try:
        from datetime import datetime

        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()

        if start > end:
            raise HTTPException(status_code=400, detail="Start date must be before or equal to end date")

        return await inventory_service.get_inventory_discrepancy_history(
            start_date=start,
            end_date=end,
            ingredient_id=ingredient_id,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid date format. Use YYYY-MM-DD. Error: {str(e)}",
        )
    except HTTPException:
        raise
    except Exception as e:
        if "only available for" in str(e).lower():
            raise HTTPException(status_code=403, detail=str(e))
        raise HTTPException(status_code=500, detail=f"Error fetching discrepancy history: {str(e)}")

@router.get("/last-eod-date", response_model=LastEodDateDTO)
async def get_last_eod_date(
    inventory_service: MaterialForecastReader = Depends(get_material_forecast_reader),
):
    """
    Get the last EOD run date for the restaurant.
    Useful for showing when cached forecast data was last generated.
    """
    return await inventory_service.get_last_eod_date()

# Ingredient names for autocomplete/search
@router.get("/ingredient_names")
async def get_ingredient_names(
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    """
    Get all ingredient names and IDs for autocomplete/search.
    """
    return await inventory_service.get_ingredient_names()

@router.get("/stock_movements", response_model=List[StockMovementItem])
async def get_stock_movements(
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    ingredient_id: int = Query(None, description="Ingredient ID (optional)"),
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    """
    Get all stock movements (inbound/outbound) for the given date range and ingredient.
    Only available for Full tier restaurants.
    """
    try:
        from datetime import datetime
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
        
        # Validate date range
        if start > end:
            raise HTTPException(
                status_code=400, 
                detail="Start date must be before or equal to end date"
            )
        
        return await inventory_service.get_stock_movements(start, end, ingredient_id)
    except ValueError as e:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid date format. Use YYYY-MM-DD. Error: {str(e)}"
        )
    except HTTPException:
        raise  # Re-raise HTTP exceptions
    except Exception as e:
        # Handle tier restriction and other service errors
        if "only available for" in str(e).lower():
            raise HTTPException(status_code=403, detail=str(e))
        raise HTTPException(status_code=500, detail=f"Error fetching stock movements: {str(e)}")


@router.get("/lot-info/{lot_id}")
async def get_lot_info(
    lot_id: int,
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    """
    Get detailed info about a lot, including supplier and pricing.
    """
    lot_info = await inventory_service.get_lot_info(lot_id)
    if not lot_info:
        raise HTTPException(status_code=404, detail="Lot not found")
    return lot_info


@router.get("/used-usage-logs/{lot_id}")
async def get_used_usage_logs(
    lot_id: int,
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    """
    Get usage logs related to used quantities for a specific lot.
    """
    logs = await inventory_service.get_used_usage_logs(lot_id)
    return logs


@router.get("/wasted-usage-logs/{lot_id}")
async def get_wasted_usage_logs(
    lot_id: int,
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    """
    Get usage logs related to wasted quantities for a specific lot.
    """
    logs = await inventory_service.get_wasted_usage_logs(lot_id)
    return logs


# 1. View Inventory (all inventory items with their lot breakdown)
@router.get("/view", response_model=List[InventoryDTO])
async def view_inventory(
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    try:
        return await inventory_service.view_inventory()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# 2. View Inventory Details for a specific inventory item
@router.get("/details/{inventory_id}", response_model=InventoryDetailsDTO)
async def view_inventory_details(
    inventory_id: int,
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    try:
        return await inventory_service.view_inventory_details(inventory_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/adjustments")
async def get_inventory_adjustments(
    inventory_service: InventoryQueryService = Depends(get_inventory_query_service),
):
    return await inventory_service.get_inventory_adjustment_log()


@router.post("/adjust-inventory", response_model=InventoryAdjustmentResultDTO)
async def adjust_inventory(
    payload: InventoryAdjustmentIn,
    inventory_service: InventoryAdjustmentService = Depends(get_inventory_adjustment_service),
):
    """
    Adjust inventory by updating the lot and inventory quantities.
    """
    try:
        response = await inventory_service.handle_inventory_adjustment(
            inventory_id=payload.inventory_id,
            lot_id=payload.lot_id,
            adjustment_quantity=payload.adjustment_quantity,
            usage_type=payload.usage_type,
            reference_id=payload.reference_id,
            notes=payload.notes,
        )
        if response["success"]:
            return response
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=response["message"]
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/set-current-stock", response_model=InventoryAdjustmentResultDTO)
async def set_current_stock(
    payload: InventorySetCurrentStockIn,
    inventory_service: InventoryAdjustmentService = Depends(get_inventory_adjustment_service),
):
    """
    Reconcile inventory to a freshly counted on-hand quantity.
    """
    try:
        response = await inventory_service.set_inventory_current_stock(
            inventory_id=payload.inventory_id,
            counted_quantity=payload.counted_quantity,
            lot_id=payload.lot_id,
            reason=payload.reason,
            notes=payload.notes,
        )
        if response["success"]:
            return response
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=response["message"])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

