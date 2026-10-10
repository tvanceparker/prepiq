import json
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.inventory_service import InventoryService
from app.services.purchasing.notes import serialize_purchase_order_notes


@pytest.fixture
def inventory_service(mock_db):
    transaction = AsyncMock()
    transaction.__aenter__.return_value = transaction
    transaction.__aexit__.return_value = None
    mock_db.begin = MagicMock(return_value=transaction)
    mock_db.begin_nested = MagicMock(return_value=transaction)
    mock_db.in_transaction = MagicMock(return_value=False)

    service = InventoryService(mock_db, 1, 'full', employee_id=7)
    service.purchase_order_repo = AsyncMock()
    service.purchase_order_item_repo = AsyncMock()
    service.inventory_repo = AsyncMock()
    service.inventory_lot_repo = AsyncMock()
    service.ingredient_supplier_repo = AsyncMock()
    service.ingredient_repo = AsyncMock()
    return service












@pytest.mark.asyncio
async def test_create_purchase_orders_from_suggestions_passes_review_context(
    inventory_service,
):
    inventory_service.purchase_order_service.create_purchase_order = AsyncMock(
        return_value={'order_id': 99, 'total_order_price': 42.0, 'status': 'cart'}
    )

    await inventory_service.create_purchase_orders_from_suggestions(
        suggestions=[
            {
                'ingredient_id': 101,
                'ingredient_name': 'Garlic',
                'ingredient_supplier_id': 201,
                'supplier_id': 301,
                'supplier_name': 'Produce Co',
                'quantity_to_order': 12.0,
                'packs_to_order': 2,
                'unit': 'lb',
                'unit_price': 4.5,
                'line_total': 54.0,
                'lead_time_days': 2,
                'lead_demand': 5.0,
                'shelf_demand': 7.0,
                'explanation': {
                    'summary': 'Suggested because stock is below reorder point.',
                    'why_reorder': {
                        'current_stock': 1.0,
                        'current_unit': 'lb',
                        'reorder_point': 4.0,
                        'lead_demand': 2.0,
                        'shelf_demand': 3.0,
                        'safety_stock': 1.0,
                        'reorder_target': 6.0,
                    },
                    'quantity_factors': {
                        'raw_order_quantity': 5.0,
                        'buffered_quantity': 5.5,
                        'final_quantity_before_pack_rounding': 5.5,
                        'converted_quantity_needed': 5.5,
                        'pack_size': 1,
                        'quantity_per_pack_item': 6.0,
                        'quantity_per_pack': 6.0,
                        'packs_to_order': 2,
                        'total_quantity_ordered': 12.0,
                        'inventory_unit': 'lb',
                        'supplier_unit': 'lb',
                    },
                    'policy_factors': {
                        'service_level_z': 1.65,
                        'abc_class': 'B',
                        'abc_multiplier': 1.1,
                        'moq': 4.0,
                        'moq_floor': 4.0,
                        'max_allowed': 100.0,
                    },
                    'supplier_factors': {
                        'selected_supplier': 'Produce Co',
                        'selection_rule': 'preferred_lowest_priority',
                        'preferred_supplier_available': True,
                        'selected_supplier_priority': 1,
                        'selected_supplier_preferred': True,
                        'pricing_available': True,
                    },
                    'assumption_flags': {
                        'inventory_source': 'inventory_summary',
                        'lead_time_source': 'supplier',
                        'moq_source': 'supplier',
                        'shelf_life_source': 'inventory',
                        'unit_conversion_fallback': False,
                        'pricing_missing': False,
                        'abc_defaulted': False,
                    },
                },
            }
        ],
        notes='Operator note',
    )

    _, kwargs = inventory_service.purchase_order_service.create_purchase_order.await_args
    assert kwargs['notes'] == 'Operator note'
    assert kwargs['review_context']['source_type'] == 'suggestion'
    assert len(kwargs['review_context']['explanation_items']) == 1
    assert kwargs['review_context']['explanation_items'][0]['ingredient_name'] == 'Garlic'


@pytest.mark.asyncio
async def test_create_purchase_orders_from_suggestions_supports_unspecified_supplier_group(
    inventory_service,
):
    inventory_service.purchase_order_service.create_purchase_order = AsyncMock(
        return_value={'order_id': 100, 'total_order_price': 0.0, 'status': 'cart'}
    )

    result = await inventory_service.create_purchase_orders_from_suggestions(
        suggestions=[
            {
                'ingredient_id': 101,
                'ingredient_name': 'Garlic',
                'ingredient_supplier_id': None,
                'supplier_id': None,
                'supplier_name': 'Unspecified supplier',
                'quantity_to_order': 12.0,
                'packs_to_order': 12,
                'unit': 'lb',
                'unit_price': 0.0,
                'line_total': 0.0,
                'lead_time_days': 0,
                'lead_demand': 5.0,
                'shelf_demand': 7.0,
                'explanation': None,
            }
        ]
    )

    assert result == [{'order_id': 100, 'total_order_price': 0.0, 'status': 'cart'}]
    inventory_service.purchase_order_service.create_purchase_order.assert_awaited_once()
    kwargs = inventory_service.purchase_order_service.create_purchase_order.await_args.kwargs
    assert kwargs['supplier_id'] is None
    assert kwargs['expected_delivery_date'] is None


def test_serialize_purchase_order_notes_serializes_review_context_dates_and_decimals():
    notes = serialize_purchase_order_notes(
        system_note='[EOD_AUTO run_date=2026-04-12 supplier_id=301]',
        review_context={
            'source_type': 'eod_auto',
            'source_run_date': date(2026, 4, 12),
            'explanation_items': [
                {
                    'ingredient_id': 101,
                    'quantity_to_order': Decimal('12.50'),
                    'usable_until_date': date(2026, 4, 14),
                }
            ],
        },
    )

    parsed = json.loads(notes)
    assert parsed['review_context']['source_run_date'] == '2026-04-12'
    assert parsed['review_context']['explanation_items'][0]['quantity_to_order'] == 12.5
    assert parsed['review_context']['explanation_items'][0]['usable_until_date'] == '2026-04-14'
