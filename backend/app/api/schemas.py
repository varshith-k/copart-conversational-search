"""Request and response bodies for the HTTP API.

Kept separate from the domain models so the wire format can evolve (pagination
envelopes, added metadata) without changing what search operates on.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.domain.filters import SearchFilters, SortOrder
from app.domain.vehicle import Vehicle


class HealthResponse(BaseModel):
    status: str
    inventory_count: int
    extractor: str


class VehicleSearchRequest(BaseModel):
    filters: SearchFilters = Field(default_factory=SearchFilters)
    limit: int = Field(default=12, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    sort: SortOrder = SortOrder.RELEVANCE


class VehicleSearchResponse(BaseModel):
    vehicles: list[Vehicle]
    total: int
    limit: int
    offset: int
    has_more: bool


class InventoryMetaResponse(BaseModel):
    """What the loaded export actually contains -- drives UI hints and demos."""

    total_lots: int
    makes: list[str]
    states: list[str]
    damage_types: list[str]
    unavailable_fields: list[str] = Field(
        description="Fields the loaded export withholds; filters on these match nothing"
    )
