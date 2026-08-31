"""The inventory access seam.

Everything above this line works in terms of `SearchFilters` and `SearchPage`.
Swapping SQLite for Postgres or OpenSearch means writing one more implementation
of `VehicleRepository`; the conversational layer does not change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.domain.filters import SearchFilters, SortOrder
from app.domain.vehicle import Vehicle


@dataclass(frozen=True)
class SearchPage:
    """One page of results plus the unpaged total."""

    vehicles: list[Vehicle]
    total: int
    limit: int
    offset: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.vehicles) < self.total


@dataclass(frozen=True)
class Vocabulary:
    """Makes, models and locations that actually exist in inventory.

    The natural-language extractor is built from this rather than a hardcoded
    list, so it recognises whatever the loaded export contains.
    """

    makes: frozenset[str] = frozenset()
    models: frozenset[str] = frozenset()
    models_by_make: dict[str, frozenset[str]] = field(default_factory=dict)
    damage_types: frozenset[str] = frozenset()
    states: frozenset[str] = frozenset()


class VehicleRepository(Protocol):
    def search(
        self,
        filters: SearchFilters,
        *,
        limit: int = 20,
        offset: int = 0,
        sort: SortOrder = SortOrder.RELEVANCE,
    ) -> SearchPage: ...

    def count(self, filters: SearchFilters) -> int: ...

    def vocabulary(self) -> Vocabulary: ...

    def total_inventory(self) -> int: ...

    def unavailable_fields(self) -> frozenset[str]: ...
