"""Per-conversation state.

The store is deliberately behind a Protocol: this in-memory implementation is
process-local and dies with the worker, which is fine for a prototype but is the
first thing to replace with Redis when the API runs on more than one instance.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import uuid4

from app.conversation.merge import FilterChange
from app.domain.filters import SearchFilters


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Turn:
    """One exchange, recording the filters that were active *after* it."""

    user_message: str
    assistant_message: str
    filters: SearchFilters
    changes: list[FilterChange]
    result_count: int
    created_at: datetime = field(default_factory=_now)


@dataclass
class Conversation:
    id: str
    filters: SearchFilters = field(default_factory=SearchFilters)
    turns: list[Turn] = field(default_factory=list)
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    def record(self, turn: Turn) -> None:
        self.turns.append(turn)
        self.filters = turn.filters
        self.updated_at = turn.created_at

    def reset(self) -> None:
        self.filters = SearchFilters()
        self.turns.clear()
        self.updated_at = _now()


class ConversationStore(Protocol):
    def create(self) -> Conversation: ...

    def get(self, conversation_id: str) -> Conversation | None: ...

    def save(self, conversation: Conversation) -> None: ...

    def delete(self, conversation_id: str) -> bool: ...


class InMemoryConversationStore:
    """Bounded, TTL-expiring conversation storage.

    Bounded on purpose: an unbounded dict keyed by a client-supplied id is a
    memory leak and a trivial denial-of-service.  Oldest conversations are
    evicted once `max_conversations` is reached.
    """

    def __init__(self, *, ttl: timedelta = timedelta(hours=2), max_conversations: int = 1_000):
        self._ttl = ttl
        self._max = max_conversations
        self._items: OrderedDict[str, Conversation] = OrderedDict()
        self._lock = threading.Lock()

    def create(self) -> Conversation:
        conversation = Conversation(id=uuid4().hex)
        self.save(conversation)
        return conversation

    def get(self, conversation_id: str) -> Conversation | None:
        with self._lock:
            self._evict_expired()
            conversation = self._items.get(conversation_id)
            if conversation is not None:
                self._items.move_to_end(conversation_id)
            return conversation

    def save(self, conversation: Conversation) -> None:
        with self._lock:
            self._evict_expired()
            self._items[conversation.id] = conversation
            self._items.move_to_end(conversation.id)
            while len(self._items) > self._max:
                self._items.popitem(last=False)

    def delete(self, conversation_id: str) -> bool:
        with self._lock:
            return self._items.pop(conversation_id, None) is not None

    def __len__(self) -> int:
        with self._lock:
            self._evict_expired()
            return len(self._items)

    def _evict_expired(self) -> None:
        cutoff = _now() - self._ttl
        for key in [k for k, v in self._items.items() if v.updated_at < cutoff]:
            del self._items[key]
