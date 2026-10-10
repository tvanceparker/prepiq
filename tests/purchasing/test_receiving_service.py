from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
import pytest
from app.services.purchasing.receiving_service import PurchaseOrderReceivingService


@pytest.fixture
def receiving_service(mock_db):
    transaction = AsyncMock()
    transaction.__aenter__.return_value = transaction
    transaction.__aexit__.return_value = None
    mock_db.begin = MagicMock(return_value=transaction)
    mock_db.begin_nested = MagicMock(return_value=transaction)
    mock_db.in_transaction = MagicMock(return_value=False)
    service = PurchaseOrderReceivingService(mock_db, 1, "full", 7)
    service.purchase_order_repo = AsyncMock()
    service.purchase_order_item_repo = AsyncMock()
    service.inventory_lot_repo = AsyncMock()
    service.ingredient_supplier_repo = AsyncMock()
    service.inventory_receipt_service.inventory_repo = AsyncMock()
    service.inventory_receipt_service.inventory_lot_repo = AsyncMock()
    service.inventory_receipt_service.ingredient_repo = AsyncMock()
    return service


@pytest.mark.asyncio
async def test_receive_purchase_order_creates_lots_updates_inventory_and_marks_delivered(
    receiving_service,
):
    purchase_order = MagicMock(status='pending', actual_delivery_date=None)
    purchase_order_item = MagicMock(
        order_item_id=11,
        ingredient_id=101,
        ingredient_supplier_id=201,
        quantity_ordered=3,
        quantity_received=None,
        unit='lb',
    )
    ingredient_supplier = MagicMock(
        ingredient_id=101,
        unit='lb',
        pack_size=2,
        quantity_per_pack_item=5,
        shelf_life_days=7,
    )
    inventory = MagicMock(inventory_id=301, quantity_on_hand=10, unit='lb')
    ingredient = MagicMock(unit='lb', average_weight_per_unit=None)
    lot = MagicMock(lot_id=401)

    receiving_service.purchase_order_repo.get_by_id.return_value = purchase_order
    receiving_service.purchase_order_item_repo.list_for_order.return_value = [purchase_order_item]
    receiving_service.inventory_lot_repo.get_by_purchase_order_item_id.return_value = None
    receiving_service.ingredient_supplier_repo.get_by_id.return_value = ingredient_supplier
    receiving_service.inventory_receipt_service.inventory_repo.get_inventory_by_ingredient.return_value = inventory
    receiving_service.inventory_receipt_service.ingredient_repo.get_by_id.return_value = ingredient
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.return_value = lot

    result = await receiving_service.receive_purchase_order(
        order_id=55,
        actual_delivery_date=date(2026, 3, 28),
    )

    receiving_service.inventory_receipt_service.inventory_lot_repo.create.assert_awaited_once()
    lot_payload = receiving_service.inventory_receipt_service.inventory_lot_repo.create.await_args.args[0]
    assert lot_payload['inventory_id'] == 301
    assert lot_payload['ingredient_id'] == 101
    assert float(lot_payload['quantity']) == 3.0
    assert lot_payload['total_received'] == 3
    assert lot_payload['receipt_source'] == 'purchase_order'
    assert lot_payload['purchase_order_id'] == 55
    assert lot_payload['purchase_order_item_id'] == 11

    receiving_service.inventory_receipt_service.inventory_repo.update.assert_awaited_once()
    update_args = receiving_service.inventory_receipt_service.inventory_repo.update.await_args.args
    assert update_args[0] == 301
    assert float(update_args[1]['quantity_on_hand']) == 13.0
    assert update_args[1]['last_delivery_date'] == date(2026, 3, 28)

    receiving_service.purchase_order_repo.update.assert_awaited_once_with(
        55,
        {'status': 'delivered', 'actual_delivery_date': date(2026, 3, 28)},
    )

    assert result == {
        'order_id': 55,
        'status': 'delivered',
        'actual_delivery_date': date(2026, 3, 28),
        'receipt_mode': 'received',
        'requested_item_count': 1,
        'newly_received_item_count': 1,
        'already_received_item_count': 0,
        'received_items': [
            {
                'order_item_id': 11,
                'ingredient_id': 101,
                'lot_id': 401,
                'quantity_ordered': 3.0,
                'quantity_received': 3.0,
                'variance_quantity': 0.0,
                'variance_status': 'matched',
                'unit': 'lb',
                'receipt_status': 'received',
            }
        ],
    }


@pytest.mark.asyncio
async def test_receive_purchase_order_returns_existing_receipt_on_replay(receiving_service):
    receiving_service.purchase_order_repo.get_by_id.return_value = MagicMock(
        status='delivered',
        actual_delivery_date=date(2026, 3, 27),
    )
    purchase_order_item = MagicMock(
        order_item_id=11,
        ingredient_id=101,
        ingredient_supplier_id=201,
        quantity_ordered=3,
        quantity_received=None,
        unit='lb',
    )
    existing_lot = MagicMock(
        lot_id=401,
        quantity=30,
        total_received=3,
        unit='lb',
    )

    receiving_service.purchase_order_item_repo.list_for_order.return_value = [purchase_order_item]
    receiving_service.inventory_lot_repo.get_by_purchase_order_item_id.return_value = existing_lot

    result = await receiving_service.receive_purchase_order(order_id=55)

    receiving_service.inventory_receipt_service.inventory_lot_repo.create.assert_not_called()
    receiving_service.inventory_receipt_service.inventory_repo.update.assert_not_called()
    receiving_service.purchase_order_repo.update.assert_not_called()
    assert result == {
        'order_id': 55,
        'status': 'delivered',
        'actual_delivery_date': date(2026, 3, 27),
        'receipt_mode': 'already_received',
        'requested_item_count': 1,
        'newly_received_item_count': 0,
        'already_received_item_count': 1,
        'received_items': [
            {
                'order_item_id': 11,
                'ingredient_id': 101,
                'lot_id': 401,
                'quantity_ordered': 3.0,
                'quantity_received': 3.0,
                'variance_quantity': 0.0,
                'variance_status': 'matched',
                'unit': 'lb',
                'receipt_status': 'already_received',
            }
        ],
    }


@pytest.mark.asyncio
async def test_receive_purchase_order_rejects_replay_with_changed_delivery_date(receiving_service):
    receiving_service.purchase_order_repo.get_by_id.return_value = MagicMock(
        status='delivered',
        actual_delivery_date=date(2026, 3, 27),
    )

    with pytest.raises(ValueError, match='delivery date cannot be changed'):
        await receiving_service.receive_purchase_order(
            order_id=55,
            actual_delivery_date=date(2026, 3, 28),
        )

    receiving_service.purchase_order_item_repo.list_for_order.assert_not_called()
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.assert_not_called()
    receiving_service.inventory_receipt_service.inventory_repo.update.assert_not_called()


@pytest.mark.asyncio
async def test_update_purchase_order_status_delivered_delegates_to_receipt(receiving_service):
    receiving_service.receive_purchase_order = AsyncMock(
        return_value={'order_id': 55, 'status': 'delivered'}
    )

    result = await receiving_service.update_purchase_order_status(55, 'delivered')

    receiving_service.receive_purchase_order.assert_awaited_once_with(55)
    assert result == {'order_id': 55, 'status': 'delivered'}


@pytest.mark.asyncio
async def test_non_receipt_status_delegates_to_purchasing(receiving_service):
    receiving_service.purchase_order_service.update_purchase_order_status = AsyncMock(
        return_value={'order_id': 55, 'status': 'cancelled'}
    )
    result = await receiving_service.update_purchase_order_status(55, 'cancelled')
    receiving_service.purchase_order_service.update_purchase_order_status.assert_awaited_once_with(55, 'cancelled')
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.assert_not_called()
    receiving_service.inventory_receipt_service.inventory_repo.update.assert_not_called()
    assert result == {'order_id': 55, 'status': 'cancelled'}


@pytest.mark.asyncio
async def test_add_inventory_from_lots_marks_manual_receipt_provenance(receiving_service):
    ingredient_supplier = MagicMock(
        ingredient_id=101,
        unit='lb',
        pack_size=1,
        quantity_per_pack_item=2,
        shelf_life_days=3,
    )
    inventory = MagicMock(inventory_id=301, quantity_on_hand=5, unit='lb')
    ingredient = MagicMock(unit='lb', average_weight_per_unit=None)
    lot = MagicMock(lot_id=999)

    receiving_service.ingredient_supplier_repo.get_by_id.return_value = ingredient_supplier
    receiving_service.inventory_receipt_service.inventory_repo.get_inventory_by_ingredient.return_value = inventory
    receiving_service.inventory_receipt_service.ingredient_repo.get_by_id.return_value = ingredient
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.return_value = lot
    receiving_service.inventory_lot_repo.get_by_purchase_order_item_id.return_value = None

    result = await receiving_service.add_inventory_from_lots(
        ingredient_supplier_id=201,
        total_received=4,
        delivery_date=date(2026, 3, 28),
    )

    lot_payload = receiving_service.inventory_receipt_service.inventory_lot_repo.create.await_args.args[0]
    assert lot_payload['receipt_source'] == 'manual_receipt'
    assert lot_payload['purchase_order_id'] is None
    assert lot_payload['purchase_order_item_id'] is None
    assert result['lot_id'] == 999


@pytest.mark.asyncio
async def test_receive_purchase_order_reuses_existing_transaction(receiving_service):
    purchase_order = MagicMock(status='pending', actual_delivery_date=None)
    purchase_order_item = MagicMock(
        order_item_id=11,
        ingredient_id=101,
        ingredient_supplier_id=201,
        unit="lb",
        quantity_ordered=3,
    )
    ingredient_supplier = MagicMock(
        ingredient_id=101,
        unit='lb',
        pack_size=2,
        quantity_per_pack_item=5,
        shelf_life_days=7,
    )
    inventory = MagicMock(inventory_id=301, quantity_on_hand=10, unit='lb')
    ingredient = MagicMock(unit='lb', average_weight_per_unit=None)
    lot = MagicMock(lot_id=401)

    receiving_service.db.in_transaction.return_value = True
    receiving_service.purchase_order_repo.get_by_id.return_value = purchase_order
    receiving_service.purchase_order_item_repo.list_for_order.return_value = [purchase_order_item]
    receiving_service.inventory_lot_repo.get_by_purchase_order_item_id.return_value = None
    receiving_service.ingredient_supplier_repo.get_by_id.return_value = ingredient_supplier
    receiving_service.inventory_receipt_service.inventory_repo.get_inventory_by_ingredient.return_value = inventory
    receiving_service.inventory_receipt_service.ingredient_repo.get_by_id.return_value = ingredient
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.return_value = lot

    result = await receiving_service.receive_purchase_order(
        order_id=55,
        actual_delivery_date=date(2026, 3, 28),
    )

    receiving_service.db.begin.assert_not_called()
    receiving_service.purchase_order_repo.update.assert_awaited_once_with(
        55,
        {'status': 'delivered', 'actual_delivery_date': date(2026, 3, 28)},
    )
    assert result['status'] == 'delivered'
    assert result['receipt_mode'] == 'received'


@pytest.mark.asyncio
async def test_receive_purchase_order_uses_item_level_received_quantities(receiving_service):
    purchase_order = MagicMock(status='pending', actual_delivery_date=None)
    purchase_order_item = MagicMock(
        order_item_id=11,
        ingredient_id=101,
        ingredient_supplier_id=201,
        quantity_ordered=3,
        quantity_received=None,
        unit='lb',
    )
    ingredient_supplier = MagicMock(
        ingredient_id=101,
        unit='lb',
        pack_size=2,
        quantity_per_pack_item=5,
        shelf_life_days=7,
    )
    inventory = MagicMock(inventory_id=301, quantity_on_hand=10, unit='lb')
    ingredient = MagicMock(unit='lb', average_weight_per_unit=None)
    lot = MagicMock(lot_id=401)

    receiving_service.purchase_order_repo.get_by_id.return_value = purchase_order
    receiving_service.purchase_order_item_repo.list_for_order.return_value = [purchase_order_item]
    receiving_service.inventory_lot_repo.get_by_purchase_order_item_id.return_value = None
    receiving_service.ingredient_supplier_repo.get_by_id.return_value = ingredient_supplier
    receiving_service.inventory_receipt_service.inventory_repo.get_inventory_by_ingredient.return_value = inventory
    receiving_service.inventory_receipt_service.ingredient_repo.get_by_id.return_value = ingredient
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.return_value = lot

    result = await receiving_service.receive_purchase_order(
        order_id=55,
        actual_delivery_date=date(2026, 3, 28),
        received_items=[{'order_item_id': 11, 'quantity_received': 2}],
    )

    lot_payload = receiving_service.inventory_receipt_service.inventory_lot_repo.create.await_args.args[0]
    assert float(lot_payload['total_received']) == 2.0
    receiving_service.purchase_order_item_repo.update.assert_any_await(
        11,
        {'quantity_received': Decimal('2.0')},
    )
    assert result['received_items'][0]['quantity_ordered'] == 3.0
    assert result['received_items'][0]['quantity_received'] == 2
    assert result['received_items'][0]['variance_quantity'] == -1.0
    assert result['received_items'][0]['variance_status'] == 'short'


@pytest.mark.asyncio
async def test_receive_purchase_order_resumes_partial_receipt_without_replaying_existing_lots(
    receiving_service,
):
    purchase_order = MagicMock(status='pending', actual_delivery_date=None)
    existing_item = MagicMock(
        order_item_id=11,
        ingredient_id=101,
        ingredient_supplier_id=201,
        quantity_ordered=3,
        quantity_received=3,
        unit='lb',
    )
    missing_item = MagicMock(
        order_item_id=12,
        ingredient_id=102,
        ingredient_supplier_id=202,
        quantity_ordered=4,
        quantity_received=None,
        unit='lb',
    )
    existing_lot = MagicMock(lot_id=401, quantity=30, total_received=3, unit='lb')
    ingredient_supplier = MagicMock(
        ingredient_id=102,
        unit='lb',
        pack_size=1,
        quantity_per_pack_item=2,
        shelf_life_days=5,
    )
    inventory = MagicMock(inventory_id=302, quantity_on_hand=10, unit='lb')
    ingredient = MagicMock(unit='lb', average_weight_per_unit=None)
    new_lot = MagicMock(lot_id=402)

    receiving_service.purchase_order_repo.get_by_id.return_value = purchase_order
    receiving_service.purchase_order_item_repo.list_for_order.return_value = [existing_item, missing_item]
    receiving_service.inventory_lot_repo.get_by_purchase_order_item_id = AsyncMock(
        side_effect=[existing_lot, None]
    )
    receiving_service.ingredient_supplier_repo.get_by_id.return_value = ingredient_supplier
    receiving_service.inventory_receipt_service.inventory_repo.get_inventory_by_ingredient.return_value = inventory
    receiving_service.inventory_receipt_service.ingredient_repo.get_by_id.return_value = ingredient
    receiving_service.inventory_receipt_service.inventory_lot_repo.create.return_value = new_lot

    result = await receiving_service.receive_purchase_order(
        order_id=55,
        actual_delivery_date=date(2026, 3, 28),
    )

    receiving_service.inventory_receipt_service.inventory_lot_repo.create.assert_awaited_once()
    create_payload = receiving_service.inventory_receipt_service.inventory_lot_repo.create.await_args.args[0]
    assert create_payload['purchase_order_item_id'] == 12
    receiving_service.inventory_receipt_service.inventory_repo.update.assert_awaited_once()
    receiving_service.purchase_order_repo.update.assert_awaited_once_with(
        55,
        {'status': 'delivered', 'actual_delivery_date': date(2026, 3, 28)},
    )
    assert result['received_items'] == [
        {
            'order_item_id': 11,
            'ingredient_id': 101,
            'lot_id': 401,
            'quantity_ordered': 3.0,
            'quantity_received': 3.0,
            'variance_quantity': 0.0,
            'variance_status': 'matched',
            'unit': 'lb',
            'receipt_status': 'already_received',
        },
        {
            'order_item_id': 12,
            'ingredient_id': 102,
            'lot_id': 402,
            'quantity_ordered': 4.0,
            'quantity_received': 4.0,
            'variance_quantity': 0.0,
            'variance_status': 'matched',
            'unit': 'lb',
            'receipt_status': 'received',
        },
    ]
    assert result['receipt_mode'] == 'resumed'
    assert result['requested_item_count'] == 2
    assert result['newly_received_item_count'] == 1
    assert result['already_received_item_count'] == 1
