"""Orchestration: one user message in, one answered turn out.

    natural language -> extract delta -> merge into conversation state
    -> reconcile against inventory -> validated SearchFilters
    -> deterministic search -> ranked page -> reply

The LLM (when enabled) participates only in the first step.  Nothing downstream
of extraction can be influenced by message text except through a validated
`SearchFilters`, which is what keeps interpretation and retrieval decoupled.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.conversation.merge import FilterChange, apply_update
from app.conversation.reconcile import reconcile_make_and_model
from app.conversation.state import Conversation, ConversationStore, Turn
from app.domain.filters import (
    FILTER_GROUPS,
    FilterUpdate,
    SearchFilters,
    SortOrder,
    expand_filter_names,
)
from app.domain.vehicle import Vehicle
from app.nlu.base import FilterExtractor
from app.search.repository import VehicleRepository
from app.services.messages import FilterChip, compose_reply, describe_filters

MAX_RELAXATION_SUGGESTIONS = 3


@dataclass(frozen=True)
class TurnOutcome:
    """Everything the API needs to answer one turn."""

    conversation_id: str
    reply: str
    filters: SearchFilters
    chips: list[FilterChip]
    vehicles: list[Vehicle]
    total: int
    limit: int
    offset: int
    has_more: bool
    extractor: str
    interpretation: tuple[str, ...] = ()
    changes: list[FilterChange] = field(default_factory=list)
    relaxations: list[tuple[str, int]] = field(default_factory=list)


class ConversationalSearchService:
    def __init__(
        self,
        *,
        repository: VehicleRepository,
        extractor: FilterExtractor,
        store: ConversationStore,
        page_size: int = 12,
    ) -> None:
        self._repository = repository
        self._extractor = extractor
        self._store = store
        self._page_size = page_size

    def start(self) -> Conversation:
        return self._store.create()

    def get(self, conversation_id: str) -> Conversation | None:
        return self._store.get(conversation_id)

    def reset(self, conversation: Conversation) -> None:
        conversation.reset()
        self._store.save(conversation)

    def handle_message(
        self,
        conversation: Conversation,
        message: str,
        *,
        limit: int | None = None,
        offset: int = 0,
        sort: SortOrder = SortOrder.RELEVANCE,
    ) -> TurnOutcome:
        vocabulary = self._repository.vocabulary()
        extraction = self._extractor.extract(
            message, current=conversation.filters, vocabulary=vocabulary
        )
        merged = apply_update(conversation.filters, extraction.update)
        filters, reconciled = reconcile_make_and_model(merged.filters, vocabulary)
        changes = merged.changes + reconciled

        outcome = self._answer(
            conversation=conversation,
            filters=filters,
            changes=changes,
            understood_anything=extraction.understood_anything,
            interpretation=extraction.understood,
            extractor=extraction.source,
            limit=limit,
            offset=offset,
            sort=sort,
        )
        conversation.record(
            Turn(
                user_message=message,
                assistant_message=outcome.reply,
                filters=filters,
                changes=changes,
                result_count=outcome.total,
            )
        )
        self._store.save(conversation)
        return outcome

    def remove_filter_group(
        self,
        conversation: Conversation,
        group: str,
        *,
        limit: int | None = None,
        sort: SortOrder = SortOrder.RELEVANCE,
    ) -> TurnOutcome:
        """Clear one criterion directly, as when a user dismisses a chip."""
        merged = apply_update(conversation.filters, FilterUpdate(remove_fields=[group]))
        outcome = self._answer(
            conversation=conversation,
            filters=merged.filters,
            changes=merged.changes,
            understood_anything=True,
            interpretation=(f"remove {group}",),
            extractor="direct",
            limit=limit,
            offset=0,
            sort=sort,
        )
        conversation.record(
            Turn(
                user_message=f"(removed {group} filter)",
                assistant_message=outcome.reply,
                filters=merged.filters,
                changes=merged.changes,
                result_count=outcome.total,
            )
        )
        self._store.save(conversation)
        return outcome

    def page(
        self,
        conversation: Conversation,
        *,
        limit: int | None = None,
        offset: int = 0,
        sort: SortOrder = SortOrder.RELEVANCE,
    ) -> TurnOutcome:
        """Fetch another page without recording a conversational turn."""
        return self._answer(
            conversation=conversation,
            filters=conversation.filters,
            changes=[],
            understood_anything=True,
            interpretation=(),
            extractor="none",
            limit=limit,
            offset=offset,
            sort=sort,
        )

    def _answer(
        self,
        *,
        conversation: Conversation,
        filters: SearchFilters,
        changes: list[FilterChange],
        understood_anything: bool,
        interpretation: tuple[str, ...],
        extractor: str,
        limit: int | None,
        offset: int,
        sort: SortOrder,
    ) -> TurnOutcome:
        page_size = limit or self._page_size
        page = self._repository.search(filters, limit=page_size, offset=offset, sort=sort)
        relaxations = self._relaxations(filters) if page.total == 0 else []
        reply = compose_reply(
            changes=changes,
            filters=filters,
            total=page.total,
            understood_anything=understood_anything,
            unavailable_fields=self._repository.unavailable_fields(),
            relaxations=relaxations,
            total_inventory=self._repository.total_inventory(),
        )
        return TurnOutcome(
            conversation_id=conversation.id,
            reply=reply,
            filters=filters,
            chips=describe_filters(filters),
            vehicles=list(page.vehicles),
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            has_more=page.has_more,
            extractor=extractor,
            interpretation=interpretation,
            changes=changes,
            relaxations=relaxations,
        )

    def _relaxations(self, filters: SearchFilters) -> list[tuple[str, int]]:
        """Which single criterion, if dropped, would return results.

        A handful of extra COUNT queries here; against an indexed store this
        would be answered by facet counts from the same query instead.
        """
        active = set(filters.active_fields())
        suggestions: list[tuple[str, int]] = []
        for group, fields in FILTER_GROUPS.items():
            if not active.intersection(fields):
                continue
            relaxed = filters.with_fields_cleared(expand_filter_names([group]))
            count = self._repository.count(relaxed)
            if count:
                suggestions.append((group, count))
        suggestions.sort(key=lambda item: item[1], reverse=True)
        return suggestions[:MAX_RELAXATION_SUGGESTIONS]
