"""Structured filtering against the repository."""

from __future__ import annotations

import pytest

from app.domain.enums import FuelType, TitleCategory, Transmission, VehicleType
from app.domain.filters import SearchFilters, SortOrder
from app.search.sqlite_repository import SqliteVehicleRepository


def lots(repository: SqliteVehicleRepository, **kwargs: object) -> set[str]:
    page = repository.search(SearchFilters(**kwargs), limit=100)
    return {vehicle.lot_number for vehicle in page.vehicles}


def test_no_filters_returns_all_inventory(repository: SqliteVehicleRepository) -> None:
    assert repository.search(SearchFilters(), limit=100).total == repository.total_inventory()


def test_make_and_model_are_anded(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, makes=["HONDA"], models=["CIVIC"]) == {"2002"}


def test_multiple_makes_are_ored(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, makes=["TESLA", "FORD"]) == {"3001", "3002"}


def test_model_matching_ignores_punctuation(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, models=["CR-V"]) == lots(repository, models=["crv"]) == {"2003"}


def test_price_range_is_inclusive(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, min_price_usd=12_000, max_price_usd=14_000) == {"1001", "2001"}


def test_year_bounds(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, min_year=2021) == {"1002", "1003", "2002", "3002"}
    assert lots(repository, min_year=2016, max_year=2017) == {"1004", "2003"}


def test_odometer_bound(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, max_odometer=30_000) == {"1002", "1003", "2002", "3002"}


def test_null_valued_lots_are_excluded_by_a_numeric_bound(
    repository: SqliteVehicleRepository,
) -> None:
    """Lot 4001 has no bid, year or odometer -- it must not satisfy a bound."""
    assert "4001" not in lots(repository, max_price_usd=1_000_000)
    assert "4001" not in lots(repository, min_year=1900)
    assert "4001" in lots(repository, makes=["NISSAN"])


def test_title_damage_fuel_transmission_and_location(
    repository: SqliteVehicleRepository,
) -> None:
    assert lots(repository, title_categories=[TitleCategory.SALVAGE]) == {"1004", "3001"}
    assert lots(repository, fuel_types=[FuelType.ELECTRIC]) == {"3002"}
    assert lots(repository, transmissions=[Transmission.MANUAL]) == {"2002"}
    assert lots(repository, vehicle_types=[VehicleType.SUV, VehicleType.PICKUP]) == {
        "2003",
        "3001",
    }
    assert lots(repository, locations=["tx"]) == {"1003", "2003"}


def test_damage_matches_primary_or_secondary(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, damage_types=["HAIL"]) == {"1004", "3002"}


def test_condition_filters(repository: SqliteVehicleRepository) -> None:
    assert lots(repository, has_keys=False) == {"3001"}
    assert "3001" not in lots(repository, run_and_drive=True)


def test_relevance_ranking_prefers_clean_running_low_mileage_lots(
    repository: SqliteVehicleRepository,
) -> None:
    page = repository.search(SearchFilters(), limit=100, sort=SortOrder.RELEVANCE)
    ranked = [vehicle.lot_number for vehicle in page.vehicles]
    assert ranked[0] == "2002"  # 2023, clean title, run & drive, 12k miles
    assert ranked.index("3001") > ranked.index("1001")  # salvage, no keys, 190k miles


def test_pagination_is_stable_and_reports_the_unpaged_total(
    repository: SqliteVehicleRepository,
) -> None:
    first = repository.search(SearchFilters(), limit=4, offset=0)
    second = repository.search(SearchFilters(), limit=4, offset=4)
    assert first.total == second.total == repository.total_inventory()
    assert first.has_more
    assert not {v.lot_number for v in first.vehicles} & {v.lot_number for v in second.vehicles}


def test_sort_orders_place_missing_values_last(repository: SqliteVehicleRepository) -> None:
    page = repository.search(SearchFilters(), limit=100, sort=SortOrder.ODOMETER_ASC)
    assert page.vehicles[-1].lot_number == "4001"


@pytest.mark.parametrize(
    ("field", "value"),
    [("min_year", 1800), ("max_price_usd", -1), ("min_odometer", -5)],
)
def test_out_of_range_filter_values_are_rejected(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        SearchFilters(**{field: value})


def test_unavailable_fields_are_detected_from_the_loaded_data() -> None:
    """An export that withholds bids reports it; one that includes them does not."""
    from tests.conftest import INVENTORY, make_vehicle

    with_bids = SqliteVehicleRepository.in_memory(INVENTORY)
    assert "current_bid_usd" not in with_bids.unavailable_fields()
    assert "vin" in with_bids.unavailable_fields()
    with_bids.close()

    without_bids = SqliteVehicleRepository.in_memory(
        [make_vehicle("9001", current_bid_usd=None)]
    )
    assert "current_bid_usd" in without_bids.unavailable_fields()
    without_bids.close()
