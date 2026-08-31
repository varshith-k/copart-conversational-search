"""Post-merge repair that needs to know what inventory actually contains.

`apply_update` deliberately knows nothing about the catalogue, so it cannot tell
that "actually Honda" has stranded a `model = CAMRY` from two turns ago.  This
step runs afterwards with the vocabulary in hand.
"""

from __future__ import annotations

from app.conversation.merge import ChangeAction, FilterChange
from app.domain.filters import SearchFilters
from app.domain.text import search_key
from app.search.repository import Vocabulary


def reconcile_make_and_model(
    filters: SearchFilters, vocabulary: Vocabulary
) -> tuple[SearchFilters, list[FilterChange]]:
    """Drop models that none of the selected makes builds.

    Switching make while a model is still active would otherwise ask for a
    "Honda Camry" and return nothing.  The make the user just named is treated
    as the intent, and the stale model constraint is released.
    """
    if not (filters.makes and filters.models and vocabulary.models_by_make):
        return filters, []

    allowed = {
        search_key(model)
        for make in filters.makes
        for model in vocabulary.models_by_make.get(make, frozenset())
    }
    if not allowed:
        return filters, []

    kept = [model for model in filters.models if search_key(model) in allowed]
    if kept == filters.models:
        return filters, []

    dropped = [model for model in filters.models if model not in kept]
    change = FilterChange(
        "models", ChangeAction.CONFLICT_CLEARED, previous=dropped, current=kept
    )
    return filters.model_copy(update={"models": kept}), [change]
