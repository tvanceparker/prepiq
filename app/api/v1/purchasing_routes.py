"""Purchasing lifecycle, suppliers and receipt coordination at existing inventory URLs."""
from typing import List, Union

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import (
    get_purchase_order_service, get_purchase_order_receiving_service, get_supplier_service,
)
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.purchasing.receiving_service import PurchaseOrderReceivingService
from app.services.purchasing.supplier_service import SupplierService
from app.schemas.inventory_dto import InventoryLotIn
from app.schemas.purchasing_dto import (
    PurchaseOrderDTO,
    PurchaseOrderCreateDTO,
    PurchaseOrderCreateResultDTO,
    PurchaseOrderItemAddResultDTO,
    PurchaseOrderItemUpdateResultDTO,
    PurchaseOrderItemDeleteResultDTO,
    PurchaseOrderDeleteResultDTO,
    PurchaseOrderItemUpdateDTO,
    PurchaseOrderStatusUpdateResultDTO,
    PurchaseOrderReceiptDTO,
    PurchaseOrderReceiptSummaryDTO,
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


@router.patch("/purchase_orders/{order_id}/status", response_model=Union[PurchaseOrderStatusUpdateResultDTO, PurchaseOrderReceiptSummaryDTO])
async def update_purchase_order_status(
    order_id: int,
    status: str,
    receiving_service: PurchaseOrderReceivingService = Depends(get_purchase_order_receiving_service),
):
    """
    Update the status of a purchase order (cart, pending, delivered, etc).
    """
    try:
        return await receiving_service.update_purchase_order_status(order_id, status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/purchase_orders/{order_id}/receive", response_model=PurchaseOrderReceiptSummaryDTO)
async def receive_purchase_order(
    order_id: int,
    payload: PurchaseOrderReceiptDTO,
    receiving_service: PurchaseOrderReceivingService = Depends(get_purchase_order_receiving_service),
):
    """
    Receive a purchase order into inventory by creating lots and updating stock.
    """
    try:
        return await receiving_service.receive_purchase_order(
            order_id=order_id,
            actual_delivery_date=payload.actual_delivery_date,
            received_items=[item.model_dump() for item in payload.received_items],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/ingredients/{ingredient_id}/suppliers")
async def get_ingredient_suppliers(
    ingredient_id: int,
    supplier_service: SupplierService = Depends(get_supplier_service),
):
    """
    Get all suppliers for a specific ingredient with pricing and pack details.
    Useful for order-by-ingredient flow where user selects ingredient first.
    """
    return await supplier_service.get_ingredient_suppliers(ingredient_id)


@router.get("/ingredient-suppliers")
async def view_ingredient_suppliers(
    supplier_service: SupplierService = Depends(get_supplier_service),
):
    """
    View all ingredients with their supplier options and packaging details.
    """
    return await supplier_service.view_ingredient_suppliers()


@router.get("/suppliers")
async def get_supplier_info(
    supplier_service: SupplierService = Depends(get_supplier_service),
):
    try:
        suppliers = await supplier_service.view_supplier_info()
        return {
            "success": True,
            "data": suppliers,
            "message": "Suppliers retrieved successfully"
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/create-ingredient-supplier/{supplier_id}")
async def create_ingredient_supplier(
    supplier_id: int,
    payload: dict,
    supplier_service: SupplierService = Depends(get_supplier_service)
):
    if not payload.get("ingredient_id"):
        raise HTTPException(status_code=400, detail="Missing ingredient_id")

    result = await supplier_service.create_ingredient_supplier(supplier_id,payload)

    if result["success"]:
        return {"detail": result["message"], "data": result.get("data")}

    raise HTTPException(status_code=400, detail=result["message"])


@router.post("/create-supplier")
async def create_supplier(
    payload: dict,
    supplier_service: SupplierService = Depends(get_supplier_service)
):
    if not payload.get("name"):
        raise HTTPException(status_code=400, detail="Missing supplier name")

    result = await supplier_service.create_supplier(payload)

    if result["success"]:
        return {"detail": result["message"], "data": result.get("data")}

    raise HTTPException(status_code=400, detail=result["message"])


@router.patch("/update-supplier")
async def update_supplier(
    payload: dict, supplier_service: SupplierService = Depends(get_supplier_service)
):
    supplier_id = payload.get("supplier_id")
    if not supplier_id:
        raise HTTPException(status_code=400, detail="Missing supplier_id")

    result = await supplier_service.update_supplier(
        supplier_id=supplier_id,
        update_data={k: v for k, v in payload.items() if k != "supplier_id"},
    )

    if result["success"]:
        return {"detail": result["message"]}
    raise HTTPException(status_code=400, detail=result["message"])


@router.patch("/update-ingredient-supplier")
async def update_ingredient_supplier(
    payload: dict, supplier_service: SupplierService = Depends(get_supplier_service)
):
    ingredient_supplier_id = payload.get("ingredient_supplier_id")
    if not ingredient_supplier_id:
        raise HTTPException(status_code=400, detail="Missing ingredient_supplier_id")

    result = await supplier_service.update_ingredient_supplier(
        ingredient_supplier_id=ingredient_supplier_id,
        update_data={k: v for k, v in payload.items() if k != "ingredient_supplier_id"},
    )

    if result["success"]:
        return {"detail": result["message"]}
    raise HTTPException(status_code=400, detail=result["message"])


@router.post("/add-lot")
async def add_inventory_lot(
    payload: InventoryLotIn,
    receiving_service: PurchaseOrderReceivingService = Depends(get_purchase_order_receiving_service),
):
    """
    Add inventory by creating a new inventory lot.
    """
    try:
        await receiving_service.add_inventory_from_lots(
            ingredient_supplier_id=payload.ingredient_supplier_id,
            total_received=payload.total_received,
            delivery_date=payload.delivery_date,
        )
        return {"detail": "✅ Inventory lot created and inventory updated."}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

