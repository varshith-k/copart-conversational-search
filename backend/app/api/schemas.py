"""Request and response bodies for the HTTP API.

Kept separate from the domain models so the wire format can evolve (pagination
envelopes, added metadata) without changing what search operates on.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.filters import SearchFilters, SortOrder
from app.domain.vehicle import Vehicle
from app.services.search_service import TurnOutcome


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
        description=(
            "Columns empty on every lot in the loaded export, measured at query "
            "time; filters on these match nothing"
        )
    )


# --- Conversational search ----------------------------------------------------

MAX_MESSAGE_LENGTH = 500


class FilterChipModel(BaseModel):
    """An active criterion, labelled for display and addressable for removal."""

    group: str
    label: str


class RelaxationSuggestion(BaseModel):
    """A criterion that, dropped on its own, would return results."""

    group: str
    result_count: int


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    limit: int | None = Field(default=None, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    sort: SortOrder = SortOrder.RELEVANCE


class TurnResponse(BaseModel):
    """One answered turn: what was said, what is now filtered, and what matched."""

    conversation_id: str
    reply: str
    filters: SearchFilters
    chips: list[FilterChipModel]
    vehicles: list[Vehicle]
    total: int
    limit: int
    offset: int
    has_more: bool
    extractor: str
    interpretation: list[str]
    suggestions: list[RelaxationSuggestion]

    @classmethod
    def from_outcome(cls, outcome: TurnOutcome) -> TurnResponse:
        return cls(
            conversation_id=outcome.conversation_id,
            reply=outcome.reply,
            filters=outcome.filters,
            chips=[FilterChipModel(group=c.group, label=c.label) for c in outcome.chips],
            vehicles=outcome.vehicles,
            total=outcome.total,
            limit=outcome.limit,
            offset=outcome.offset,
            has_more=outcome.has_more,
            extractor=outcome.extractor,
            interpretation=list(outcome.interpretation),
            suggestions=[
                RelaxationSuggestion(group=group, result_count=count)
                for group, count in outcome.relaxations
            ],
        )


class TurnSummary(BaseModel):
    user_message: str
    assistant_message: str
    result_count: int
    created_at: datetime


class ConversationResponse(BaseModel):
    conversation_id: str
    filters: SearchFilters
    chips: list[FilterChipModel]
    turns: list[TurnSummary]
