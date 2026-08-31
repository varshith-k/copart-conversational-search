"""HTTP routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.dependencies import RepositoryDep, SearchServiceDep, SettingsDep
from app.api.schemas import (
    ConversationResponse,
    FilterChipModel,
    HealthResponse,
    InventoryMetaResponse,
    MessageRequest,
    TurnResponse,
    TurnSummary,
    VehicleSearchRequest,
    VehicleSearchResponse,
)
from app.conversation.state import Conversation
from app.domain.filters import FILTER_GROUPS, SortOrder
from app.services.messages import describe_filters
from app.services.search_service import ConversationalSearchService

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


# --- Conversational search ----------------------------------------------------


def _load_conversation(service: ConversationalSearchService, conversation_id: str) -> Conversation:
    conversation = service.get(conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Unknown or expired conversation. Start a new one at POST /api/conversations.",
        )
    return conversation


@router.post("/conversations", response_model=ConversationResponse, status_code=201)
def create_conversation(service: SearchServiceDep) -> ConversationResponse:
    return _to_conversation_response(service.start())


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(conversation_id: str, service: SearchServiceDep) -> ConversationResponse:
    return _to_conversation_response(_load_conversation(service, conversation_id))


@router.post("/conversations/{conversation_id}/messages", response_model=TurnResponse)
def post_message(
    conversation_id: str, request: MessageRequest, service: SearchServiceDep
) -> TurnResponse:
    """Answer one conversational turn against the conversation's active filters."""
    conversation = _load_conversation(service, conversation_id)
    outcome = service.handle_message(
        conversation,
        request.message,
        limit=request.limit,
        offset=request.offset,
        sort=request.sort,
    )
    return TurnResponse.from_outcome(outcome)


@router.delete("/conversations/{conversation_id}/filters/{group}", response_model=TurnResponse)
def remove_filter(
    conversation_id: str, group: str, service: SearchServiceDep
) -> TurnResponse:
    """Clear one criterion, as when a user dismisses its chip."""
    conversation = _load_conversation(service, conversation_id)
    if group not in FILTER_GROUPS:
        raise HTTPException(status_code=400, detail=f"Unknown filter group: {group}")
    return TurnResponse.from_outcome(service.remove_filter_group(conversation, group))


@router.post("/conversations/{conversation_id}/reset", response_model=ConversationResponse)
def reset_conversation(conversation_id: str, service: SearchServiceDep) -> ConversationResponse:
    conversation = _load_conversation(service, conversation_id)
    service.reset(conversation)
    return _to_conversation_response(conversation)


def _to_conversation_response(conversation: Conversation) -> ConversationResponse:
    return ConversationResponse(
        conversation_id=conversation.id,
        filters=conversation.filters,
        chips=[
            FilterChipModel(group=chip.group, label=chip.label)
            for chip in describe_filters(conversation.filters)
        ],
        turns=[
            TurnSummary(
                user_message=turn.user_message,
                assistant_message=turn.assistant_message,
                result_count=turn.result_count,
                created_at=turn.created_at,
            )
            for turn in conversation.turns
        ],
    )


@router.get("/conversations/{conversation_id}/results", response_model=TurnResponse)
def get_results(
    conversation_id: str,
    service: SearchServiceDep,
    limit: int = 12,
    offset: int = 0,
    sort: SortOrder = SortOrder.RELEVANCE,
) -> TurnResponse:
    """Re-page or re-sort the current filters without recording a turn."""
    conversation = _load_conversation(service, conversation_id)
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100")
    outcome = service.page(conversation, limit=limit, offset=offset, sort=sort)
    return TurnResponse.from_outcome(outcome)
