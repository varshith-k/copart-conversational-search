"""Turning filter state into words.

Both the chips in the UI and the assistant's reply are generated here so they
can never drift apart, and so the wording lives in one place instead of being
duplicated in TypeScript.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.conversation.merge import ChangeAction, FilterChange
from app.domain.filters import FILTER_GROUPS, SearchFilters

# Filter fields -> the inventory column they bound, for reporting when an export
# does not populate that column.
FILTER_FIELD_COLUMNS: dict[str, str] = {
    "min_price_usd": "current_bid_usd",
    "max_price_usd": "current_bid_usd",
    "min_repair_cost_usd": "repair_cost_usd",
    "max_repair_cost_usd": "repair_cost_usd",
    "min_odometer": "odometer",
    "max_odometer": "odometer",
    "min_year": "year",
    "max_year": "year",
}

_FIELD_GROUPS: dict[str, str] = {
    field_name: group for group, fields in FILTER_GROUPS.items() for field_name in fields
}


@dataclass(frozen=True)
class FilterChip:
    """One active criterion, as shown to the user."""

    group: str
    label: str


def _money(value: float) -> str:
    return f"${value:,.0f}"


def _miles(value: float) -> str:
    return f"{value:,.0f} mi"


# Words that read wrong in title case.
_ACRONYMS = frozenset({"SUV", "ATV", "RV", "EV", "BMW", "GMC", "AMC", "MG", "USA"})


def _titles(values: list[str]) -> str:
    return ", ".join(_title_case(value) for value in values)


def _title_case(value: str) -> str:
    words = value.replace("_", " ").split()
    return " ".join(
        word.upper() if word.upper() in _ACRONYMS else word.title() for word in words
    )


def _range_label(
    low: float | None,
    high: float | None,
    render: Callable[[float], str],
    prefix: str,
) -> str | None:
    if low is not None and high is not None:
        return f"{prefix}: {render(low)}\u2013{render(high)}"
    if high is not None:
        return f"{prefix}: up to {render(high)}"
    if low is not None:
        return f"{prefix}: {render(low)}+"
    return None


def describe_filters(filters: SearchFilters) -> list[FilterChip]:
    """Human labels for every active criterion, in a stable reading order."""
    chips: list[FilterChip] = []

    def add(group: str, label: str | None) -> None:
        if label:
            chips.append(FilterChip(group=group, label=label))

    if filters.makes:
        add("make", f"Make: {_titles(filters.makes)}")
    if filters.models:
        add("model", f"Model: {_titles(filters.models)}")

    add("year", _range_label(filters.min_year, filters.max_year, lambda v: f"{v:.0f}", "Year"))
    add("price", _range_label(filters.min_price_usd, filters.max_price_usd, _money, "Price"))
    add("mileage", _range_label(filters.min_odometer, filters.max_odometer, _miles, "Mileage"))
    add(
        "repair_cost",
        _range_label(
            filters.min_repair_cost_usd, filters.max_repair_cost_usd, _money, "Repair est"
        ),
    )

    if filters.title_categories:
        add("title", f"Title: {_titles([str(v) for v in filters.title_categories])}")
    if filters.damage_types:
        add("damage", f"Damage: {_titles(filters.damage_types)}")
    if filters.vehicle_types:
        add("vehicle_type", f"Type: {_titles([str(v) for v in filters.vehicle_types])}")
    if filters.fuel_types:
        add("fuel", f"Fuel: {_titles([str(v) for v in filters.fuel_types])}")
    if filters.transmissions:
        add("transmission", f"Transmission: {_titles([str(v) for v in filters.transmissions])}")
    if filters.drivetrains:
        add("drivetrain", f"Drivetrain: {', '.join(str(v).upper() for v in filters.drivetrains)}")
    if filters.locations:
        add("location", f"Location: {', '.join(filters.locations)}")

    if filters.run_and_drive is not None:
        add("condition", "Runs & drives" if filters.run_and_drive else "Not running")
    if filters.has_keys is not None:
        add("condition", "Has keys" if filters.has_keys else "No keys")

    return chips


def _removed_groups(changes: list[FilterChange]) -> list[str]:
    groups: list[str] = []
    for change in changes:
        if change.action is ChangeAction.REMOVED:
            group = _FIELD_GROUPS.get(change.field_name, change.field_name)
            if group not in groups:
                groups.append(group)
    return groups


def _conflict_sentences(changes: list[FilterChange]) -> list[str]:
    sentences: list[str] = []
    for change in changes:
        if change.action is not ChangeAction.CONFLICT_CLEARED:
            continue
        if change.field_name == "models":
            dropped = ", ".join(str(v).title() for v in change.previous or [])
            sentences.append(f"{dropped} isn't made by that make, so I dropped it.")
        else:
            label = change.field_name.replace("_usd", "").replace("_", " ")
            sentences.append(f"That contradicted the existing {label}, so I cleared it.")
    return sentences


def compose_reply(
    *,
    changes: list[FilterChange],
    filters: SearchFilters,
    total: int,
    understood_anything: bool,
    unavailable_fields: frozenset[str],
    relaxations: list[tuple[str, int]],
    total_inventory: int,
) -> str:
    """Write the assistant's turn."""
    if any(change.action is ChangeAction.RESET for change in changes):
        return f"Starting fresh. All {total_inventory:,} lots are back in scope."

    if not understood_anything and not changes:
        return (
            "I didn't catch any search criteria in that. Try something like "
            '"Toyota Camrys under 80,000 miles", "2020 or newer", or '
            '"clean title only".'
        )

    parts: list[str] = []

    removed = _removed_groups(changes)
    if removed:
        parts.append(f"Dropped the {' and '.join(r.replace('_', ' ') for r in removed)} filter.")
    parts.extend(_conflict_sentences(changes))

    chips = describe_filters(filters)
    criteria = " · ".join(chip.label for chip in chips) if chips else "no filters"

    if total:
        parts.append(f"{total:,} lot{'s' if total != 1 else ''} match {criteria}.")
    else:
        parts.append(f"No lots match {criteria}.")
        blocked = _blocked_by_missing_data(filters, unavailable_fields)
        if blocked:
            parts.append(blocked)
        elif relaxations:
            group, count = relaxations[0]
            parts.append(
                f"Dropping the {group.replace('_', ' ')} filter would give you {count:,}."
            )

    return " ".join(parts)


def _blocked_by_missing_data(
    filters: SearchFilters, unavailable_fields: frozenset[str]
) -> str | None:
    """Explain a zero-result search caused by an unpopulated column."""
    blocking = {
        _FIELD_GROUPS.get(field_name, field_name)
        for field_name in filters.active_fields()
        if FILTER_FIELD_COLUMNS.get(field_name) in unavailable_fields
    }
    if not blocking:
        return None
    groups = " and ".join(sorted(group.replace("_", " ") for group in blocking))
    return (
        f"The loaded Copart export publishes no {groups} data on any lot, so that "
        f"filter can never match. Remove it to see results."
    )
