"""Tenant-safe manual mappings and automatic match proposals."""

from decimal import Decimal, InvalidOperation
from fastapi import HTTPException
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.integrations.pos_item_mappings_repo import POSItemMappingsRepository
from app.services.integrations.menu_matcher import POSMenuMatcher
from app.schemas.integrations.pos_dto import POSItemMappingResponse, POSItemMappingsListResponse, BatchAutoMatchResponse
from app.utils.logger_helpers import log_method


def mapping_response(mapping):
    # The existing HTTP contract uses ISO strings rather than datetime fields.
    return POSItemMappingResponse(
        **{
            key: getattr(mapping, key)
            for key in (
                "mapping_id",
                "restaurant_id",
                "pos_provider",
                "external_item_id",
                "external_item_name",
                "menu_item_id",
                "confidence_score",
                "mapping_status",
            )
        },
        created_at=mapping.created_at.isoformat(),
        updated_at=mapping.updated_at.isoformat()
    )


class POSMappingService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.mapping_repo = POSItemMappingsRepository(db, restaurant_id)
        self.matcher = POSMenuMatcher(
            db, restaurant_id, self.menu_repo, self.mapping_repo
        )

    async def _validate(self, data):
        if data.get("pos_provider") not in {"square", "toast", "clover"}:
            raise HTTPException(status_code=400, detail="Invalid POS provider")
        if not data.get("external_item_id") or len(data["external_item_id"]) > 255:
            raise HTTPException(
                status_code=400,
                detail="external_item_id must contain 1 to 255 characters",
            )
        if data.get("mapping_status") not in {"auto", "manual", "unmapped"}:
            raise HTTPException(status_code=400, detail="Invalid mapping status")
        try:
            confidence = Decimal(str(data.get("confidence_score", 0)))
            if not confidence.is_finite() or not 0 <= confidence <= 1:
                raise ValueError()
        except (InvalidOperation, ValueError, TypeError):
            raise HTTPException(
                status_code=400, detail="Confidence must be between 0 and 1"
            ) from None
        if data.get("menu_item_id") is not None:
            item = await self.menu_repo.get_by_id(data["menu_item_id"], for_update=True)
            if not item or not item.is_active:
                raise HTTPException(
                    status_code=400,
                    detail="Active menu item not found for this restaurant",
                )
        elif data["mapping_status"] != "unmapped":
            raise HTTPException(
                status_code=400, detail="A confirmed mapping requires a menu item"
            )

    async def _upsert(self, data):
        await self._validate(data)
        existing = await self.mapping_repo.get_mapping(
            data["external_item_id"], data["pos_provider"], for_update=True
        )
        if existing:
            return await self.mapping_repo.update(
                existing.mapping_id, data, for_update=True
            )
        return await self.mapping_repo.create_mapping(**data)

    @log_method("Get POS Item Mappings")
    async def list_mappings(self, pos_provider=None):
        mappings = await self.mapping_repo.get_all_mappings(pos_provider)
        return POSItemMappingsListResponse(
            mappings=[mapping_response(m) for m in mappings],
            total=len(mappings),
            unmapped_count=sum(m.mapping_status == "unmapped" for m in mappings),
            auto_mapped_count=sum(m.mapping_status == "auto" for m in mappings),
            manual_mapped_count=sum(m.mapping_status == "manual" for m in mappings),
        )

    @log_method("Create POS Item Mapping")
    async def create_mapping(self, dto):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            return mapping_response(await self._upsert(dto.model_dump()))

    @log_method("Update POS Item Mapping")
    async def update_mapping(self, mapping_id, dto):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            mapping = await self.mapping_repo.get_by_id_for_update(mapping_id)
            if not mapping:
                raise HTTPException(status_code=404, detail="Mapping not found")
            updates = dto.model_dump(exclude_unset=True)
            data = {
                key: updates.get(key, getattr(mapping, key))
                for key in (
                    "external_item_id",
                    "pos_provider",
                    "external_item_name",
                    "menu_item_id",
                    "confidence_score",
                    "mapping_status",
                )
            }
            await self._validate(data)
            return mapping_response(
                await self.mapping_repo.update(mapping_id, data, for_update=True)
            )

    @log_method("Delete POS Item Mapping")
    async def delete_mapping(self, mapping_id):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            if not await self.mapping_repo.delete_mapping(mapping_id):
                raise HTTPException(status_code=404, detail="Mapping not found")
            return {"status": "deleted", "mapping_id": mapping_id}

    @log_method("Get Unmapped POS Items")
    async def get_unmapped_items(self, provider):
        rows = await self.mapping_repo.get_unmapped_items(provider)
        return {
            "unmapped_items": [mapping_response(m) for m in rows],
            "count": len(rows),
        }

    @log_method("Resolve POS Item Mapping")
    async def resolve_item(self, external_item_id, external_item_name, provider):
        if not external_item_id:
            return None
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            existing = await self.mapping_repo.get_mapping(
                external_item_id, provider, for_update=True
            )
            if existing and existing.mapping_status in {"auto", "manual"}:
                item = await self.menu_repo.get_by_id(
                    existing.menu_item_id, for_update=True
                )
                # Archived/deleted mappings require review, never ingest against them.
                return item.menu_item_id if item and item.is_active else None
            match = await self.matcher.find_best_match(external_item_name or "")
            item, confidence = match if match else (None, 0)
            confirmed = (
                item is not None
                and confidence >= self.matcher.HIGH_CONFIDENCE_THRESHOLD
            )
            await self._upsert(
                {
                    "external_item_id": external_item_id,
                    "pos_provider": provider,
                    "external_item_name": external_item_name,
                    "menu_item_id": item.menu_item_id if item else None,
                    "confidence_score": confidence,
                    "mapping_status": "auto" if confirmed else "unmapped",
                }
            )
            return item.menu_item_id if confirmed else None

    @log_method("Batch Auto-Match POS Items")
    async def batch_auto_match(self, dto):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            matched = 0
            for item in dto.items:
                if (
                    not isinstance(item, dict)
                    or not item.get("external_item_id")
                    or not item.get("external_item_name")
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="Each item requires external_item_id and external_item_name",
                    )
                matched += bool(
                    await self.resolve_item(
                        item["external_item_id"],
                        item["external_item_name"],
                        dto.pos_provider,
                    )
                )
            return BatchAutoMatchResponse(
                matched=matched, unmapped=len(dto.items) - matched, total=len(dto.items)
            )
