"""Mapping raw Copart export values onto the domain vocabulary."""

from __future__ import annotations

import pytest

from app.domain.enums import (
    Drivetrain,
    FuelType,
    OdometerBrand,
    RunCondition,
    TitleCategory,
    Transmission,
    VehicleType,
)
from app.ingest import normalize as norm


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("[PREMIUM]", None),
        ("", None),
        ("   ", None),
        ("UNKNOWN", None),
        ("  FRONT   END ", "FRONT END"),
    ],
)
def test_clean_text_treats_export_sentinels_as_missing(raw: str, expected: str | None) -> None:
    assert norm.clean_text(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CHEVY", "CHEVROLET"),
        ("CHEV", "CHEVROLET"),
        ("TOYT", "TOYOTA"),
        ("MERCEDES BENZ", "MERCEDES-BENZ"),
        ("LINC - LINCOLN", "LINCOLN"),
        ("FRHT - FREIGHTLINER", "FREIGHTLINER"),
        ("Ford", "FORD"),
    ],
)
def test_copart_make_spellings_fold_to_one_name(raw: str, expected: str) -> None:
    assert norm.normalize_make(raw) == expected


def test_a_placeholder_model_group_falls_back_to_the_detailed_name() -> None:
    assert norm.normalize_model("ALL Models", "MUSTANG") == "MUSTANG"
    assert norm.normalize_model("ALL OTHER", "PROMASTER 3500") == "PROMASTER 3500"
    assert norm.normalize_model("CAMRY", "CAMRY LE") == "CAMRY"
    assert norm.normalize_model("", "") is None


@pytest.mark.parametrize(
    ("body_style", "type_code", "expected"),
    [
        ("SPORT UTILITY VEHICLE", "V", VehicleType.SUV),
        ("4DR SPOR", "V", VehicleType.SUV),
        ("SPORT UTILITY TRUCK", "V", VehicleType.SUV),
        ("SPORT PICKUP", "V", VehicleType.PICKUP),
        ("CREW PIC", "V", VehicleType.PICKUP),
        ("SPORTS VAN", "V", VehicleType.VAN),
        ("TRACTOR TRUCK", "U", VehicleType.TRUCK),
        ("SIDE BY SIDE", "A", VehicleType.ATV),
        ("BUS SCHOOL", "B", VehicleType.BUS),
        ("MOTORIZED HOME", "R", VehicleType.RV),
        ("ROAD", "C", VehicleType.MOTORCYCLE),
        ("", "C", VehicleType.MOTORCYCLE),
        ("", "V", None),
    ],
)
def test_body_style_classification(
    body_style: str, type_code: str, expected: VehicleType | None
) -> None:
    assert norm.normalize_vehicle_type(body_style, type_code) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Copart names the default axle on 4x4 lots; they are still 4x4.
        ("4X4 W/REAR WHEEL DRV", Drivetrain.FOUR_WHEEL_DRIVE),
        ("4X4 W/FRONT WHL DRV", Drivetrain.FOUR_WHEEL_DRIVE),
        ("FOUR BY FOUR", Drivetrain.FOUR_WHEEL_DRIVE),
        ("ALL WHEEL DRIVE", Drivetrain.ALL_WHEEL_DRIVE),
        ("Front-wheel Drive", Drivetrain.FRONT_WHEEL_DRIVE),
        ("REAR WHEEL DRIVE", Drivetrain.REAR_WHEEL_DRIVE),
        ("4X2", Drivetrain.REAR_WHEEL_DRIVE),
    ],
)
def test_drivetrain_classification(raw: str, expected: Drivetrain) -> None:
    assert norm.normalize_drivetrain(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ELECTRIC AND GAS HYBRID", FuelType.HYBRID),
        ("HYBRID ENGINE", FuelType.HYBRID),
        ("FLEXIBLE FUEL", FuelType.FLEX_FUEL),
        ("COMPRESSED NATURAL GAS", FuelType.NATURAL_GAS),
        ("ELECTRIC", FuelType.ELECTRIC),
        ("Gas", FuelType.GAS),
        ("DIESEL", FuelType.DIESEL),
    ],
)
def test_fuel_classification_prefers_the_most_specific_match(
    raw: str, expected: FuelType
) -> None:
    assert norm.normalize_fuel_type(raw) == expected


def test_transmission_and_condition_codes() -> None:
    assert norm.normalize_transmission("AUTOMATIC") is Transmission.AUTOMATIC
    assert norm.normalize_transmission("NONE") is Transmission.OTHER
    assert norm.normalize_transmission("") is None
    assert norm.normalize_run_condition("Run & Drive Verified") is RunCondition.RUN_AND_DRIVE
    assert norm.normalize_run_condition("Vehicle Starts") is RunCondition.STARTS
    assert norm.normalize_run_condition("DEFAULT") is RunCondition.UNKNOWN


def test_only_yes_and_no_become_a_key_boolean() -> None:
    assert norm.normalize_has_keys("YES") is True
    assert norm.normalize_has_keys("NO") is False
    assert norm.normalize_has_keys("EXM") is None, "an undocumented code is not a guess"


def test_odometer_brands() -> None:
    assert norm.normalize_odometer_brand("A") is OdometerBrand.ACTUAL
    assert norm.normalize_odometer_brand("N") is OdometerBrand.NOT_ACTUAL
    assert norm.normalize_odometer_brand("X") is OdometerBrand.UNKNOWN


def test_documented_title_codes_are_labelled_and_others_are_not_guessed() -> None:
    assert norm.normalize_title("CT") == ("CT", TitleCategory.CLEAN, "Clear Title")
    assert norm.normalize_title("ST") == ("ST", TitleCategory.SALVAGE, "Salvage Title")
    assert norm.normalize_title("CD") == (
        "CD",
        TitleCategory.NON_REPAIRABLE,
        "Certificate of Destruction",
    )
    assert norm.normalize_title("BP") == ("BP", TitleCategory.OTHER, None)
    assert norm.normalize_title("") == (None, TitleCategory.OTHER, None)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("15,000", 15_000.0), ("$1,234.50", 1_234.5), ("[PREMIUM]", None), ("abc", None)],
)
def test_numeric_parsing(raw: str, expected: float | None) -> None:
    assert norm.parse_float(raw) == expected


def test_date_parsing_accepts_the_formats_the_export_uses() -> None:
    assert str(norm.parse_date("2026-08-19")) == "2026-08-19"
    assert str(norm.parse_date("2026-08-19 01:06:08.000")) == "2026-08-19"
    assert norm.parse_date("not a date") is None
