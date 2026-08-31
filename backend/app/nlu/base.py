"""The extraction seam.

An extractor turns one user message into a `FilterUpdate`.  It never sees the
inventory and never chooses vehicles -- that is the search layer's job.  Keeping
the interface this narrow is what lets the rule-based and LLM implementations be
swapped, compared, or chained without touching anything downstream.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.domain.filters import FilterUpdate, SearchFilters
from app.search.repository import Vocabulary


@dataclass(frozen=True)
class ExtractionResult:
    """What one turn was understood to mean."""

    update: FilterUpdate
    understood: tuple[str, ...] = ()
    source: str = "rules"
    notes: tuple[str, ...] = field(default=())

    @property
    def understood_anything(self) -> bool:
        return not self.update.is_noop


class FilterExtractor(Protocol):
    name: str

    def extract(
        self, message: str, *, current: SearchFilters, vocabulary: Vocabulary
    ) -> ExtractionResult: ...
