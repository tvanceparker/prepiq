import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.db.models.pos_item_mappings_orm import POSItemMapping
from app.schemas.pos_dto import (
    POSItemMappingCreate,
    POSItemMappingUpdate,
    BatchAutoMatchRequest,
)
from app.services.integrations.mapping_service import POSMappingService


def service(db, tenant=1):
    return POSMappingService(db, tenant, "basic", None)


@pytest.mark.asyncio
async def test_manual_mapping_list_patch_clear_delete_and_scope(sales_db):
    svc = service(sales_db)
    mapping = await svc.create_mapping(
        POSItemMappingCreate(
            external_item_id="sq1",
            pos_provider="square",
            external_item_name="Burger",
            menu_item_id=11,
            mapping_status="manual",
            confidence_score=1,
        )
    )
    assert isinstance(mapping.created_at, str)
    listing = await svc.list_mappings("square")
    assert (listing.total, listing.manual_mapped_count) == (1, 1)
    assert (await service(sales_db, 2).list_mappings()).total == 0
    with pytest.raises(HTTPException) as error:
        await service(sales_db, 2).update_mapping(
            mapping.mapping_id, POSItemMappingUpdate(menu_item_id=21)
        )
    assert error.value.status_code == 404
    changed = await svc.update_mapping(
        mapping.mapping_id, POSItemMappingUpdate(menu_item_id=12)
    )
    assert changed.menu_item_id == 12 and changed.mapping_status == "manual"
    cleared = await svc.update_mapping(
        mapping.mapping_id,
        POSItemMappingUpdate(menu_item_id=None, mapping_status="unmapped"),
    )
    assert cleared.menu_item_id is None
    assert (await svc.get_unmapped_items("square"))["count"] == 1
    assert (await svc.delete_mapping(mapping.mapping_id))["status"] == "deleted"
    with pytest.raises(HTTPException):
        await svc.delete_mapping(mapping.mapping_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data",
    [
        {"menu_item_id": 21, "mapping_status": "manual"},
        {"menu_item_id": 13, "mapping_status": "manual"},
        {"mapping_status": "manual"},
        {"mapping_status": "wrong"},
        {"pos_provider": "bad"},
        {"confidence_score": float("nan")},
        {"confidence_score": 2},
        {"external_item_id": ""},
    ],
)
async def test_invalid_mappings_rejected(sales_db, data):
    with pytest.raises(HTTPException):
        await service(sales_db).create_mapping(
            POSItemMappingCreate(
                **{"external_item_id": "sq1", "pos_provider": "square", **data}
            )
        )
    assert (await sales_db.scalars(select(POSItemMapping))).all() == []


@pytest.mark.asyncio
async def test_auto_matching_preserves_manual_maps_and_requires_review(sales_db):
    svc = service(sales_db)
    await svc.create_mapping(
        POSItemMappingCreate(
            external_item_id="manual",
            pos_provider="square",
            menu_item_id=12,
            mapping_status="manual",
        )
    )
    stats = await svc.batch_auto_match(
        BatchAutoMatchRequest(
            pos_provider="square",
            items=[
                {"external_item_id": "manual", "external_item_name": "Burger"},
                {"external_item_id": "auto", "external_item_name": " Burger "},
                {"external_item_id": "review", "external_item_name": "Burg xxx"},
                {"external_item_id": "none", "external_item_name": "zzzzzzz"},
            ],
        )
    )
    assert (stats.matched, stats.unmapped, stats.total) == (2, 2, 4)
    assert await svc.resolve_item("manual", "Burger", "square") == 12
    assert await svc.resolve_item("auto", "Burger", "square") == 11
    assert await svc.resolve_item("review", "Burg xxx", "square") is None
    assert await svc.resolve_item(None, "Burger", "square") is None
    rows = (await sales_db.scalars(select(POSItemMapping))).all()
    assert len(rows) == 4
    manual = next(r for r in rows if r.external_item_id == "manual")
    assert manual.menu_item_id == 12 and manual.mapping_status == "manual"
    assert svc.matcher.calculate_similarity("Burger", " burger ") == 1
    assert svc.matcher.calculate_similarity(None, "Burger") == 0


@pytest.mark.asyncio
async def test_batch_validation_failure_rolls_back_prior_matches(sales_db):
    with pytest.raises(HTTPException):
        await service(sales_db).batch_auto_match(
            BatchAutoMatchRequest(
                pos_provider="square",
                items=[
                    {"external_item_id": "sq1", "external_item_name": "Burger"},
                    {"external_item_id": "sq2"},
                ],
            )
        )
    assert (await sales_db.scalars(select(POSItemMapping))).all() == []


@pytest.mark.asyncio
async def test_mapping_outer_rollback(sales_db):
    await service(sales_db).resolve_item("sq1", "Burger", "square")
    await sales_db.rollback()
    assert (await sales_db.scalars(select(POSItemMapping))).all() == []
