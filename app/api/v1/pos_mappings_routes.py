"""Existing POS mapping URLs backed by the integrations owner."""

from typing import Optional
from fastapi import APIRouter, Depends
from app.api.dependencies import get_pos_mapping_service
from app.services.integrations.mapping_service import POSMappingService
from app.schemas.pos_dto import (
    POSItemMappingResponse,
    POSItemMappingCreate,
    POSItemMappingUpdate,
    POSItemMappingsListResponse,
    BatchAutoMatchRequest,
    BatchAutoMatchResponse,
)
from app.utils.logger_helpers import log_route

router = APIRouter(prefix="/pos/mappings", tags=["POS Mappings"])


@router.get("", response_model=POSItemMappingsListResponse)
@log_route("Get POS Item Mappings")
async def get_pos_item_mappings(
    pos_provider: Optional[str] = None,
    service: POSMappingService = Depends(get_pos_mapping_service),
):
    return await service.list_mappings(pos_provider)


@router.post("", response_model=POSItemMappingResponse)
@log_route("Create POS Item Mapping")
async def create_pos_item_mapping(
    mapping_data: POSItemMappingCreate,
    service: POSMappingService = Depends(get_pos_mapping_service),
):
    return await service.create_mapping(mapping_data)


@router.put("/{mapping_id}", response_model=POSItemMappingResponse)
@log_route("Update POS Item Mapping")
async def update_pos_item_mapping(
    mapping_id: int,
    mapping_data: POSItemMappingUpdate,
    service: POSMappingService = Depends(get_pos_mapping_service),
):
    return await service.update_mapping(mapping_id, mapping_data)


@router.delete("/{mapping_id}")
@log_route("Delete POS Item Mapping")
async def delete_pos_item_mapping(
    mapping_id: int, service: POSMappingService = Depends(get_pos_mapping_service)
):
    return await service.delete_mapping(mapping_id)


@router.post("/auto-match", response_model=BatchAutoMatchResponse)
@log_route("Batch Auto-Match POS Items")
async def batch_auto_match(
    request_data: BatchAutoMatchRequest,
    service: POSMappingService = Depends(get_pos_mapping_service),
):
    return await service.batch_auto_match(request_data)


@router.get("/unmapped")
@log_route("Get Unmapped POS Items")
async def get_unmapped_items(
    pos_provider: str, service: POSMappingService = Depends(get_pos_mapping_service)
):
    return await service.get_unmapped_items(pos_provider)
