"""HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import RepositoryDep, SettingsDep
from app.api.schemas import (
    HealthResponse,
    InventoryMetaResponse,
    VehicleSearchRequest,
    VehicleSearchResponse,
)

# Columns Copart's public export withholds.  Surfaced so the UI can explain why
# a price filter returns nothing instead of looking broken.
UNAVAILABLE_IN_PUBLIC_EXPORT = [
    "current_bid_usd",
    "buy_it_now_usd",
    "estimated_retail_value_usd",
    "vin",
    "image_url",
]

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse)
def health(repository: RepositoryDep, settings: SettingsDep) -> HealthResponse:
    return HealthResponse(
        status="ok",
        inventory_count=repository.total_inventory(),
        extractor="llm" if settings.llm_enabled else "rules",
    )


@router.post("/vehicles/search", response_model=VehicleSearchResponse)
def search_vehicles(
    request: VehicleSearchRequest, repository: RepositoryDep
) -> VehicleSearchResponse:
    """Structured search, bypassing the conversational layer."""
    page = repository.search(
        request.filters, limit=request.limit, offset=request.offset, sort=request.sort
    )
    return VehicleSearchResponse(
        vehicles=page.vehicles,
        total=page.total,
        limit=page.limit,
        offset=page.offset,
        has_more=page.has_more,
    )


@router.get("/meta/inventory", response_model=InventoryMetaResponse)
def inventory_meta(repository: RepositoryDep) -> InventoryMetaResponse:
    vocabulary = repository.vocabulary()
    return InventoryMetaResponse(
        total_lots=repository.total_inventory(),
        makes=sorted(vocabulary.makes),
        states=sorted(vocabulary.states),
        damage_types=sorted(vocabulary.damage_types),
        unavailable_fields=UNAVAILABLE_IN_PUBLIC_EXPORT,
    )
