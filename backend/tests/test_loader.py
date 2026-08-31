"""Reading a Copart export: header variance, bad rows, and withheld fields."""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from app.domain.enums import TitleCategory
from app.ingest.copart_csv import CopartInventoryLoader

HEADER = (
    "lotId,vin,year,make,modelGroup,modelDetail,bodyStyle,vehicleType,mileage,"
    "odometerBrand,damageDescription,saleTitleType,hasKeys,runsDrives,drivetrain,"
    "transmission,fuelType,repairCost,estRetailValue,highBid,saleDate,locationCity,"
    "locationState,imageUrl\n"
)
ROW = (
    "85759775,[PREMIUM],2018,FORD,ALL Models,MUSTANG,COUPE,V,63002,A,FRONT END,CT,"
    "YES,Run & Drive Verified,Rear-wheel drive,AUTOMATIC,GAS,16769.98,[PREMIUM],"
    "[PREMIUM],2026-08-19,WILMINGTON,ca,[PREMIUM]\n"
)


def write(tmp_path: Path, content: str, name: str = "export.csv") -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_a_row_maps_onto_the_domain_model(tmp_path: Path) -> None:
    vehicles, report = CopartInventoryLoader(write(tmp_path, HEADER + ROW)).load()

    assert report.imported == 1
    assert report.errors == 0
    vehicle = vehicles[0]
    assert vehicle.lot_number == "85759775"
    assert vehicle.make == "FORD"
    assert vehicle.model == "MUSTANG", "the catch-all model group falls back to the detail"
    assert vehicle.odometer == 63_002
    assert vehicle.title_category is TitleCategory.CLEAN
    assert vehicle.location_state == "CA", "state codes are upper-cased"
    assert vehicle.lot_url == "https://www.copart.com/lot/85759775"


def test_withheld_columns_become_null_rather_than_a_sentinel_string(
    tmp_path: Path,
) -> None:
    vehicles, _ = CopartInventoryLoader(write(tmp_path, HEADER + ROW)).load()

    vehicle = vehicles[0]
    assert vehicle.vin is None
    assert vehicle.current_bid_usd is None
    assert vehicle.estimated_retail_value_usd is None
    assert vehicle.image_url is None
    assert vehicle.repair_cost_usd == 16_769.98, "non-premium money is still imported"


def test_headers_are_matched_by_alias_so_a_different_export_still_loads(
    tmp_path: Path,
) -> None:
    path = write(
        tmp_path,
        "Lot Number,Year,Make,Model,Odometer,Title Type,Location State\n"
        "123,2020,honda,CIVIC,42000,ST,fl\n",
    )
    vehicles, report = CopartInventoryLoader(path).load()

    assert report.imported == 1
    assert vehicles[0].make == "HONDA"
    assert vehicles[0].model == "CIVIC"
    assert vehicles[0].odometer == 42_000
    assert vehicles[0].title_category is TitleCategory.SALVAGE


def test_gzipped_exports_load_identically(tmp_path: Path) -> None:
    path = tmp_path / "export.csv.gz"
    path.write_bytes(gzip.compress((HEADER + ROW).encode()))

    vehicles, report = CopartInventoryLoader(path).load()
    assert report.imported == 1
    assert vehicles[0].lot_number == "85759775"


def test_duplicate_lot_numbers_are_counted_and_skipped(tmp_path: Path) -> None:
    _, report = CopartInventoryLoader(write(tmp_path, HEADER + ROW + ROW)).load()

    assert report.imported == 1
    assert report.skipped_duplicate_lot == 1


def test_rows_without_a_lot_number_or_make_are_skipped(tmp_path: Path) -> None:
    rows = HEADER + ROW + ",,2018,FORD,,,,,,,,,,,,,,,,,,,,\n" + "999,,2018,,,,,,,,,,,,,,,,,,,,\n"
    _, report = CopartInventoryLoader(write(tmp_path, rows)).load()

    assert report.imported == 1
    assert report.skipped_missing_required == 2


def test_unparseable_numbers_are_dropped_without_failing_the_row(tmp_path: Path) -> None:
    bad = ROW.replace(",63002,", ",not-a-number,").replace(",2018,", ",bogus,")
    vehicles, report = CopartInventoryLoader(write(tmp_path, HEADER + bad)).load()

    assert report.imported == 1
    assert report.errors == 0
    assert vehicles[0].odometer is None
    assert vehicles[0].year is None


def test_implausible_values_are_treated_as_missing(tmp_path: Path) -> None:
    bad = ROW.replace(",2018,", ",1650,").replace(",63002,", ",99999999,")
    vehicles, _ = CopartInventoryLoader(write(tmp_path, HEADER + bad)).load()

    assert vehicles[0].year is None
    assert vehicles[0].odometer is None


def test_an_export_without_the_required_columns_fails_loudly(tmp_path: Path) -> None:
    path = write(tmp_path, "colour,doors\nred,4\n")

    with pytest.raises(ValueError, match="missing required column"):
        CopartInventoryLoader(path).load()


def test_the_report_summarises_the_run(tmp_path: Path) -> None:
    _, report = CopartInventoryLoader(write(tmp_path, HEADER + ROW + ROW)).load()

    summary = report.summary()
    assert "imported       : 1" in summary
    assert "duplicate lots : 1" in summary
    assert report.total_rows == 2
