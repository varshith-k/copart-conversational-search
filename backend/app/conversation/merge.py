"""How a turn's `FilterUpdate` changes the active `SearchFilters`.

These rules are the heart of multi-turn behaviour, so they are deliberately
explicit and independently testable.  A turn is applied in a fixed order:

    reset  ->  remove  ->  set  ->  add  ->  repair contradictions

`remove` runs before `set` so "forget the price cap, make it under 20k" ends up
with the new cap rather than nothing.  Fields the turn never mentions are left
exactly as they were, which is what carries requirements across turns.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.domain.filters import FilterUpdate, SearchFilters, expand_filter_names


class ChangeAction(StrEnum):
    SET = "set"
    ADDED = "added"
    REMOVED = "removed"
    RESET = "reset"
    CONFLICT_CLEARED = "conflict_cleared"


@dataclass(frozen=True)
class FilterChange:
    """One field-level change, used to explain the turn back to the user."""

    field_name: str
    action: ChangeAction
    previous: Any = None
    current: Any = None


@dataclass
class MergeResult:
    filters: SearchFilters
    changes: list[FilterChange] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.changes)


def _is_list_field(name: str) -> bool:
    annotation = SearchFilters.model_fields[name].annotation
    return getattr(annotation, "__origin__", None) is list


def apply_update(current: SearchFilters, update: FilterUpdate) -> MergeResult:
    """Merge one turn's delta into the active filters."""
    payload = current.model_dump()
    empty = SearchFilters().model_dump()
    changes: list[FilterChange] = []

    if update.reset:
        if current.active_fields():
            changes.append(FilterChange("*", ChangeAction.RESET))
        payload = dict(empty)

    for name in expand_filter_names(update.remove_fields):
        if payload[name] != empty[name]:
            changes.append(FilterChange(name, ChangeAction.REMOVED, previous=payload[name]))
        payload[name] = empty[name]

    for name, value in update.set_values.items():
        if payload[name] != value:
            changes.append(
                FilterChange(name, ChangeAction.SET, previous=payload[name], current=value)
            )
        payload[name] = value

    for name, values in update.add_values.items():
        if not _is_list_field(name):
            # "also X" only means anything for multi-valued fields; for a scalar
            # bound the only sensible reading is replacement.
            if payload[name] != values[-1]:
                changes.append(
                    FilterChange(name, ChangeAction.SET, previous=payload[name], current=values[-1])
                )
            payload[name] = values[-1]
            continue
        existing = list(payload[name] or [])
        merged = existing + [value for value in values if value not in existing]
        if merged != existing:
            changes.append(
                FilterChange(name, ChangeAction.ADDED, previous=existing, current=merged)
            )
        payload[name] = merged

    merged_filters = SearchFilters(**payload)
    touched = _touched_fields(update)
    return _repair_contradictions(merged_filters, touched, changes)


def _touched_fields(update: FilterUpdate) -> set[str]:
    return set(update.set_values) | set(update.add_values)


def _repair_contradictions(
    filters: SearchFilters, touched: set[str], changes: list[FilterChange]
) -> MergeResult:
    """Resolve bounds the merge left mutually unsatisfiable.

    "Under $10k" followed by "actually at least $20k" leaves min above max, which
    can only ever return nothing.  The bound the user just gave is treated as
    authoritative and the stale opposite bound is dropped.  When one turn sets
    both bounds backwards ("between 25k and 15k") they are swapped instead,
    since the intent is unambiguous.
    """
    payload = filters.model_dump()

    for low_name, high_name in SearchFilters.RANGE_PAIRS:
        low, high = payload[low_name], payload[high_name]
        if low is None or high is None or low <= high:
            continue

        low_touched, high_touched = low_name in touched, high_name in touched
        if low_touched and high_touched:
            payload[low_name], payload[high_name] = high, low
            changes.append(
                FilterChange(low_name, ChangeAction.SET, previous=low, current=high)
            )
            changes.append(
                FilterChange(high_name, ChangeAction.SET, previous=high, current=low)
            )
        else:
            stale = high_name if low_touched else low_name
            changes.append(
                FilterChange(stale, ChangeAction.CONFLICT_CLEARED, previous=payload[stale])
            )
            payload[stale] = None

    return MergeResult(filters=SearchFilters(**payload), changes=changes)
