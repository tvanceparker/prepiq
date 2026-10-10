"""Purchase-order unit regressions migrated from the inventory service."""
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace

import pytest

from app.services.purchasing.order_service import PurchaseOrderService
from app.services.utils.purchase_order_note_helper import serialize_purchase_order_notes


@pytest.fixture
def purchase_order_service():
    db = MagicMock()
    transaction = AsyncMock()
    transaction.__aenter__.return_value = transaction
    transaction.__aexit__.return_value = None
    db.begin_nested.return_value = transaction
    service = PurchaseOrderService(db, 1, "full", 7)
    for name in ("purchase_order_repo", "purchase_order_item_repo", "supplier_repo",
                 "ingredient_repo", "ingredient_supplier_repo", "inventory_lot_repo"):
        setattr(service, name, AsyncMock())
    return service


@pytest.mark.asyncio
async def test_detail_with_missing_ingredient_and_missing_legacy_receipt_quantity(purchase_order_service):
    purchase_order_service.purchase_order_repo.get_by_id.return_value = SimpleNamespace(
        order_id=55, restaurant_id=1, supplier_id=None, order_date=date(2026, 4, 5),
        expected_delivery_date=None, actual_delivery_date=None, status="delivered",
        total_order_price=14, notes=None,
    )
    purchase_order_service.purchase_order_item_repo.list_for_order.return_value = [SimpleNamespace(
        order_item_id=11, order_id=55, ingredient_id=101, ingredient_supplier_id=201,
        quantity_ordered=4, quantity_received=None, pack_quantity=None, pack_count=None,
        unit="kg", unit_price=3.5, total_item_price=14,
    )]
    purchase_order_service.ingredient_repo.get_by_id.return_value = None
    purchase_order_service.inventory_lot_repo.get_by_purchase_order_item_id.return_value = SimpleNamespace(total_received=None)
    detail = await purchase_order_service.get_purchase_order_detail(55)
    assert detail["items"][0]["ingredient_name"] == "Unknown"
    assert detail["items"][0]["quantity_received"] is None


@pytest.mark.asyncio
async def test_item_update_handles_repository_not_finding_item(purchase_order_service):
    purchase_order_service.purchase_order_repo.get_by_id.return_value = SimpleNamespace(order_id=55, status="cart")
    purchase_order_service.purchase_order_item_repo.get_by_id.return_value = SimpleNamespace(
        order_id=55, quantity_ordered=4, unit_price=3.5,
    )
    purchase_order_service.purchase_order_item_repo.update.return_value = None
    assert await purchase_order_service.update_purchase_order_item(55, 11, {}) is None
    purchase_order_service.purchase_order_repo.update.assert_not_called()


@pytest.mark.asyncio
async def test_update_purchase_order_status_refreshes_stale_expected_delivery_on_submit(
    purchase_order_service,
):
    purchase_order_service.purchase_order_repo.get_by_id.return_value = MagicMock(
        expected_delivery_date=date(2026, 4, 4),
    )
    purchase_order_service.purchase_order_item_repo.list_for_order.return_value = [
        MagicMock(ingredient_supplier_id=201),
        MagicMock(ingredient_supplier_id=202),
    ]
    purchase_order_service.ingredient_supplier_repo.get_by_id = AsyncMock(
        side_effect=[
            MagicMock(lead_time_days=1),
            MagicMock(lead_time_days=3),
        ]
    )

    with patch('app.services.purchasing.order_service.date') as mock_date:
        mock_date.today.return_value = date(2026, 4, 5)
        result = await purchase_order_service.update_purchase_order_status(55, 'pending')

    purchase_order_service.purchase_order_repo.update.assert_awaited_once_with(
        55,
        {'status': 'pending', 'expected_delivery_date': date(2026, 4, 8)},
    )
    assert result == {
        'order_id': 55,
        'status': 'pending',
        'expected_delivery_date': date(2026, 4, 8),
        'expected_delivery_refreshed': True,
    }


@pytest.mark.asyncio
async def test_delete_purchase_order_deletes_draft(purchase_order_service):
    purchase_order_service.purchase_order_repo.get_by_id.return_value = MagicMock(
        order_id=55,
        status='cart',
    )
    purchase_order_service.purchase_order_repo.delete.return_value = True

    result = await purchase_order_service.delete_purchase_order(55)

    purchase_order_service.purchase_order_repo.delete.assert_awaited_once_with(55)
    assert result == {
        'order_id': 55,
        'deleted': True,
        'status_before_delete': 'cart',
        'message': 'Draft purchase order 55 deleted successfully.',
    }


@pytest.mark.asyncio
async def test_delete_purchase_order_rejects_non_draft(purchase_order_service):
    purchase_order_service.purchase_order_repo.get_by_id.return_value = MagicMock(
        order_id=55,
        status='pending',
    )

    with pytest.raises(ValueError, match='only draft purchase orders can be modified'):
        await purchase_order_service.delete_purchase_order(55)

    purchase_order_service.purchase_order_repo.delete.assert_not_called()


@pytest.mark.asyncio
async def test_remove_item_from_purchase_order_rejects_non_draft(purchase_order_service):
    purchase_order_service.purchase_order_repo.get_by_id.return_value = MagicMock(
        order_id=55,
        status='pending',
    )

    with pytest.raises(ValueError, match='only draft purchase orders can be modified'):
        await purchase_order_service.remove_item_from_purchase_order(55, 11)

    purchase_order_service.purchase_order_item_repo.get_by_id.assert_not_called()


@pytest.mark.asyncio
async def test_get_purchase_order_detail_parses_review_context_and_stale_eta(purchase_order_service):
    purchase_order = MagicMock(
        order_id=55,
        restaurant_id=1,
        supplier_id=301,
        order_date=date(2026, 4, 2),
        expected_delivery_date=date(2026, 4, 4),
        actual_delivery_date=None,
        status='pending',
        total_order_price=Decimal('42.00'),
        notes=serialize_purchase_order_notes(
            user_note='Operator note',
            system_note='[EOD_AUTO run_date=2026-04-02 supplier_id=301]',
            review_context={
                'source_type': 'eod_auto',
                'source_run_date': '2026-04-02',
                'explanation_items': [
                    {
                        'ingredient_id': 101,
                        'ingredient_name': 'Garlic',
                        'quantity_to_order': 12.0,
                        'unit': 'lb',
                    }
                ],
            },
        ),
    )
    purchase_order_service.purchase_order_repo.get_by_id.return_value = purchase_order
    purchase_order_service.purchase_order_item_repo.list_for_order.return_value = [
        MagicMock(
            order_item_id=11,
            order_id=55,
            ingredient_id=101,
            ingredient_supplier_id=201,
            quantity_ordered=12,
            unit='lb',
            unit_price=3.5,
            total_item_price=42.0,
        )
    ]
    purchase_order_service.supplier_repo = AsyncMock()
    purchase_order_service.supplier_repo.get_by_id.return_value = MagicMock(name='Produce Co')
    purchase_order_service.ingredient_repo.get_by_id.return_value = MagicMock(name='Garlic')

    with patch('app.services.purchasing.order_service.date') as mock_date:
        mock_date.today.return_value = date(2026, 4, 5)
        result = await purchase_order_service.get_purchase_order_detail(55)

    assert result['notes'] == 'Operator note'
    assert result['expected_delivery_stale'] is True
    assert result['review_context']['source_type'] == 'eod_auto'
    assert result['review_context']['explanation_items'][0]['ingredient_name'] == 'Garlic'

