"""Filter chips and the assistant's wording."""

from __future__ import annotations

from app.domain.enums import FuelType, TitleCategory, VehicleType
from app.domain.filters import SearchFilters
from app.services.messages import compose_reply, describe_filters


def labels(**kwargs: object) -> list[str]:
    return [chip.label for chip in describe_filters(SearchFilters(**kwargs))]


def test_ranges_read_naturally() -> None:
    assert labels(max_price_usd=15_000) == ["Price: up to $15,000"]
    assert labels(min_price_usd=5_000) == ["Price: $5,000+"]
    assert labels(min_year=2015, max_year=2020) == ["Year: 2015\u20132020"]
    assert labels(max_odometer=50_000) == ["Mileage: up to 50,000 mi"]


def test_acronyms_are_not_title_cased() -> None:
    assert labels(vehicle_types=[VehicleType.SUV]) == ["Type: SUV"]
    assert labels(fuel_types=[FuelType.FLEX_FUEL]) == ["Fuel: Flex Fuel"]
    assert labels(title_categories=[TitleCategory.NON_REPAIRABLE]) == [
        "Title: Non Repairable"
    ]


def test_chips_carry_the_group_that_removes_them() -> None:
    chips = describe_filters(SearchFilters(makes=["TOYOTA"], max_price_usd=1))
    assert {chip.group for chip in chips} == {"make", "price"}


def test_a_zero_result_reply_blames_the_unpopulated_column_when_that_is_the_cause() -> None:
    reply = compose_reply(
        changes=[],
        filters=SearchFilters(max_price_usd=15_000),
        total=0,
        understood_anything=True,
        unavailable_fields=frozenset({"current_bid_usd"}),
        relaxations=[("price", 10)],
        total_inventory=100,
    )
    assert "publishes no price data" in reply


def test_a_zero_result_reply_suggests_a_relaxation_when_data_is_present() -> None:
    reply = compose_reply(
        changes=[],
        filters=SearchFilters(max_price_usd=15_000),
        total=0,
        understood_anything=True,
        unavailable_fields=frozenset(),
        relaxations=[("price", 10)],
        total_inventory=100,
    )
    assert "Dropping the price filter would give you 10." in reply
