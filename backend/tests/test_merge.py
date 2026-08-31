"""Merge semantics: how one turn's delta changes the active filters."""

from __future__ import annotations

from app.conversation.merge import ChangeAction, apply_update
from app.domain.enums import TitleCategory
from app.domain.filters import FilterUpdate, SearchFilters


def test_unmentioned_fields_are_carried_forward() -> None:
    current = SearchFilters(makes=["TOYOTA"], max_price_usd=15_000, min_year=2018)
    result = apply_update(current, FilterUpdate(set_values={"max_odometer": 60_000}))
    assert result.filters.makes == ["TOYOTA"]
    assert result.filters.max_price_usd == 15_000
    assert result.filters.min_year == 2018
    assert result.filters.max_odometer == 60_000


def test_set_replaces_rather_than_merges() -> None:
    current = SearchFilters(makes=["TOYOTA"], max_price_usd=15_000)
    result = apply_update(current, FilterUpdate(set_values={"makes": ["HONDA"]}))
    assert result.filters.makes == ["HONDA"]
    assert result.filters.max_price_usd == 15_000


def test_add_unions_into_a_list_field() -> None:
    current = SearchFilters(models=["CAMRY"])
    result = apply_update(current, FilterUpdate(add_values={"models": ["ACCORD"]}))
    assert result.filters.models == ["CAMRY", "ACCORD"]


def test_add_is_idempotent() -> None:
    current = SearchFilters(makes=["TOYOTA"])
    result = apply_update(current, FilterUpdate(add_values={"makes": ["TOYOTA"]}))
    assert result.filters.makes == ["TOYOTA"]
    assert not result.changed


def test_add_on_a_scalar_field_replaces_it() -> None:
    """"also under 10k" cannot mean two maximum prices."""
    current = SearchFilters(max_price_usd=20_000)
    result = apply_update(current, FilterUpdate(add_values={"max_price_usd": [10_000]}))
    assert result.filters.max_price_usd == 10_000


def test_remove_clears_a_field_group() -> None:
    current = SearchFilters(makes=["HONDA"], min_price_usd=5_000, max_price_usd=20_000)
    result = apply_update(current, FilterUpdate(remove_fields=["price"]))
    assert result.filters.min_price_usd is None
    assert result.filters.max_price_usd is None
    assert result.filters.makes == ["HONDA"]


def test_removal_is_applied_before_a_set_in_the_same_turn() -> None:
    """"forget the price cap, make it under 20k" keeps the new cap."""
    current = SearchFilters(max_price_usd=15_000)
    result = apply_update(
        current,
        FilterUpdate(remove_fields=["price"], set_values={"max_price_usd": 20_000}),
    )
    assert result.filters.max_price_usd == 20_000


def test_reset_clears_everything() -> None:
    current = SearchFilters(makes=["TOYOTA"], max_price_usd=15_000)
    result = apply_update(current, FilterUpdate(reset=True))
    assert result.filters.is_empty
    assert result.changes[0].action is ChangeAction.RESET


def test_a_new_bound_wins_over_a_stale_opposing_bound() -> None:
    """max 10k then "at least 20k" can never match; the older bound is dropped."""
    current = SearchFilters(max_price_usd=10_000)
    result = apply_update(current, FilterUpdate(set_values={"min_price_usd": 20_000}))
    assert result.filters.min_price_usd == 20_000
    assert result.filters.max_price_usd is None
    assert any(c.action is ChangeAction.CONFLICT_CLEARED for c in result.changes)


def test_a_backwards_range_given_in_one_turn_is_swapped() -> None:
    result = apply_update(
        SearchFilters(),
        FilterUpdate(set_values={"min_year": 2022, "max_year": 2018}),
    )
    assert result.filters.min_year == 2018
    assert result.filters.max_year == 2022


def test_the_documented_three_turn_sequence() -> None:
    filters = SearchFilters(makes=["TOYOTA"], max_price_usd=15_000)

    filters = apply_update(filters, FilterUpdate(set_values={"max_price_usd": 20_000})).filters
    assert (filters.makes, filters.max_price_usd) == (["TOYOTA"], 20_000)

    filters = apply_update(filters, FilterUpdate(set_values={"makes": ["HONDA"]})).filters
    assert (filters.makes, filters.max_price_usd) == (["HONDA"], 20_000)

    filters = apply_update(filters, FilterUpdate(remove_fields=["price"])).filters
    assert (filters.makes, filters.max_price_usd) == (["HONDA"], None)


def test_changes_describe_what_happened() -> None:
    current = SearchFilters(makes=["TOYOTA"], max_price_usd=15_000)
    result = apply_update(
        current,
        FilterUpdate(
            set_values={"title_categories": [TitleCategory.CLEAN]},
            remove_fields=["price"],
        ),
    )
    actions = {(c.field_name, c.action) for c in result.changes}
    assert ("max_price_usd", ChangeAction.REMOVED) in actions
    assert ("title_categories", ChangeAction.SET) in actions
