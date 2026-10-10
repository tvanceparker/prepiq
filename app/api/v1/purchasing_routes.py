"""Purchase-order reads and draft mutations under the existing inventory URLs."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_purchase_order_service
from app.services.purchasing.order_service import PurchaseOrderService
from app.schemas.inventory_dto import (
    PurchaseOrderDTO,
    PurchaseOrderCreateDTO,
    PurchaseOrderCreateResultDTO,
    PurchaseOrderItemAddResultDTO,
    PurchaseOrderItemUpdateResultDTO,
    PurchaseOrderItemDeleteResultDTO,
    PurchaseOrderDeleteResultDTO,
    PurchaseOrderItemUpdateDTO,
)

router = APIRouter(prefix="/inventory", tags=["Inventory"])

@router.post("/purchase_orders", response_model=PurchaseOrderCreateResultDTO)
async def create_purchase_order(
    po: PurchaseOrderCreateDTO,
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    Create a new purchase order with items.
    """
    return await purchase_order_service.create_purchase_order(
        supplier_id=po.supplier_id,
        expected_delivery_date=po.expected_delivery_date,
        items=[item.model_dump() for item in po.items],
        notes=po.notes,
    )


@router.get("/purchase_orders", response_model=List[PurchaseOrderDTO])
async def list_purchase_orders(
    status: str = Query(None),
    supplier_id: int = Query(None),
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    List purchase orders, optionally filter by status or supplier.
    """
    return await purchase_order_service.get_purchase_orders(status=status, supplier_id=supplier_id)


@router.get("/purchase_orders/{order_id}", response_model=PurchaseOrderDTO)
async def get_purchase_order_detail(
    order_id: int,
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    Get a single purchase order with items.
    """
    result = await purchase_order_service.get_purchase_order_detail(order_id)
    if not result:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return result


@router.post("/purchase_orders/{order_id}/items", response_model=PurchaseOrderItemAddResultDTO)
async def add_item_to_purchase_order(
    order_id: int,
    item: dict,
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    Add an item to an existing purchase order.
    """
    try:
        return await purchase_order_service.add_item_to_purchase_order(order_id, item)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/purchase_orders/{order_id}/items/{order_item_id}", response_model=PurchaseOrderItemUpdateResultDTO)
async def update_purchase_order_item(
    order_id: int,
    order_item_id: int,
    payload: PurchaseOrderItemUpdateDTO,
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    Update an existing purchase order item and recalculate order total.
    """
    try:
        result = await purchase_order_service.update_purchase_order_item(
            order_id, order_item_id, payload.model_dump(exclude_none=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result:
        raise HTTPException(status_code=404, detail="Purchase order item not found")
    return result


@router.delete("/purchase_orders/{order_id}/items/{order_item_id}", response_model=PurchaseOrderItemDeleteResultDTO)
async def remove_item_from_purchase_order(
    order_id: int,
    order_item_id: int,
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    Remove an item from a purchase order.
    """
    try:
        return await purchase_order_service.remove_item_from_purchase_order(order_id, order_item_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/purchase_orders/{order_id}", response_model=PurchaseOrderDeleteResultDTO)
async def delete_purchase_order(
    order_id: int,
    purchase_order_service: PurchaseOrderService = Depends(get_purchase_order_service),
):
    """
    Delete a draft purchase order.
    """
    try:
        return await purchase_order_service.delete_purchase_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

