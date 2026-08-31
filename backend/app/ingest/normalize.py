"""Pure functions mapping raw Copart export values onto the domain vocabulary.

Kept free of I/O so the mapping rules can be unit-tested directly against the
messy values that appear in real exports.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from app.domain.enums import (
    Drivetrain,
    FuelType,
    OdometerBrand,
    RunCondition,
    TitleCategory,
    Transmission,
    VehicleType,
)

# The public export replaces paid-tier fields with this literal.
PREMIUM_SENTINEL = "[PREMIUM]"
_MISSING = {"", "UNKNOWN", "N/A", "NA", "NULL", "-", PREMIUM_SENTINEL}

_WHITESPACE = re.compile(r"\s+")


def clean_text(value: str | None) -> str | None:
    """Collapse whitespace and map export sentinels and blanks to None."""
    if value is None:
        return None
    collapsed = _WHITESPACE.sub(" ", value).strip()
    return None if collapsed.upper() in _MISSING else collapsed


def parse_int(value: str | None) -> int | None:
    number = parse_float(value)
    return None if number is None else int(number)


def parse_float(value: str | None) -> float | None:
    text = clean_text(value)
    if text is None:
        return None
    try:
        return float(text.replace(",", "").replace("$", ""))
    except ValueError:
        return None


def parse_date(value: str | None) -> date | None:
    text = clean_text(value)
    if text is None:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


# Copart's export mixes full names with its own short codes and a
# "CODE - FULL NAME" form.  All three appear for the same manufacturer, so they
# are folded together at ingest rather than being papered over at query time.
MAKE_ALIASES: dict[str, str] = {
    "CHEV": "CHEVROLET",
    "CHEVY": "CHEVROLET",
    "HOND": "HONDA",
    "MERCEDES": "MERCEDES-BENZ",
    "MERCEDES BENZ": "MERCEDES-BENZ",
    "NISS": "NISSAN",
    "POLA": "POLARIS",
    "TOYT": "TOYOTA",
    "VW": "VOLKSWAGEN",
}


def normalize_make(value: str | None) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    upper = text.upper()
    if " - " in upper:  # "LINC - LINCOLN" -> "LINCOLN"
        upper = upper.split(" - ")[-1].strip()
    return MAKE_ALIASES.get(upper, upper)


# Copart records a model *group* plus a more specific *detail*.  For a few
# hundred lots the group is a catch-all, in which case the detail is the only
# usable model name.
_MODEL_GROUP_PLACEHOLDERS = {"ALL MODELS", "ALL OTHER", "OTHER", "ALL"}


def normalize_model(model_group: str | None, model_detail: str | None) -> str | None:
    group = clean_text(model_group)
    if group and group.upper() not in _MODEL_GROUP_PLACEHOLDERS:
        return group.upper()
    detail = clean_text(model_detail)
    return detail.upper() if detail else None


# Ordered longest-intent-first: "SPORT UTILITY TRUCK" must classify as an SUV,
# not a truck.  Copart truncates some values at eight characters, so the
# patterns stay within that prefix where possible.
_BODY_STYLE_RULES: tuple[tuple[tuple[str, ...], VehicleType], ...] = (
    (("SPORT UTILITY", "SUV", "4DR SPOR", "2DR SPOR"), VehicleType.SUV),
    (("PICKUP", "CREW PIC"), VehicleType.PICKUP),
    (("BUS",), VehicleType.BUS),
    (("MOTORIZED HOME", "MOTOR HOME"), VehicleType.RV),
    (("TRAILER",), VehicleType.TRAILER),
    (("SIDE BY SIDE", "ATV", "ALL TERR", "OFF-ROAD"), VehicleType.ATV),
    (("BOAT",), VehicleType.BOAT),
    (
        ("TRACTOR", "STRAIGHT TRUCK", "CONVENTIONAL CAB", "TILT CAB", "CUTAWAY", "TRUCK"),
        VehicleType.TRUCK,
    ),
    (("CHASSIS",), VehicleType.TRUCK),
    (("VAN", "CARGO VA"), VehicleType.VAN),
    (("SEDAN", "LIMOUSINE", "HEARSE"), VehicleType.SEDAN),
    (("HATCHBAC",), VehicleType.HATCHBACK),
    (("WAGON",), VehicleType.WAGON),
    (("CONVERTI", "ROADSTER", "SPYDER"), VehicleType.CONVERTIBLE),
    (("COUPE",), VehicleType.COUPE),
    (
        ("MOTORCYCLE", "SCOOTER", "DIRT BIKE", "ENDURO", "AUTOCYCLE", "MOPED"),
        VehicleType.MOTORCYCLE,
    ),
)

# Only 'V', 'C' and 'K' are documented by Copart.  'C' is used as a fallback for
# motorcycle body styles ("ROAD", "CRUISER", "TOURING") that are meaningless on
# their own; the other codes are left to body-style classification.
_CYCLE_TYPE_CODE = "C"


def normalize_vehicle_type(body_style: str | None, type_code: str | None) -> VehicleType | None:
    style = clean_text(body_style)
    if style:
        upper = style.upper()
        for patterns, vehicle_type in _BODY_STYLE_RULES:
            if any(pattern in upper for pattern in patterns):
                return vehicle_type
    if clean_text(type_code) == _CYCLE_TYPE_CODE:
        return VehicleType.MOTORCYCLE
    return VehicleType.OTHER if style else None


_FUEL_RULES: tuple[tuple[tuple[str, ...], FuelType], ...] = (
    (("HYBRID",), FuelType.HYBRID),
    (("ELECTRIC",), FuelType.ELECTRIC),
    (("DIESEL",), FuelType.DIESEL),
    (("FLEX",), FuelType.FLEX_FUEL),
    (("NATURAL GAS", "CNG", "PROPANE", "LPG"), FuelType.NATURAL_GAS),
    (("GAS", "GASOLINE"), FuelType.GAS),
)


def normalize_fuel_type(value: str | None) -> FuelType | None:
    text = clean_text(value)
    if text is None:
        return None
    upper = text.upper()
    for patterns, fuel in _FUEL_RULES:
        if any(pattern in upper for pattern in patterns):
            return fuel
    return FuelType.OTHER


def normalize_transmission(value: str | None) -> Transmission | None:
    text = clean_text(value)
    if text is None:
        return None
    upper = text.upper()
    if "AUTO" in upper:
        return Transmission.AUTOMATIC
    if "MANUAL" in upper or "STICK" in upper:
        return Transmission.MANUAL
    return Transmission.OTHER


# Order matters: Copart writes four-wheel-drive lots as "4X4 W/REAR WHEEL DRV",
# naming the transfer case's default axle.  Those are 4x4 vehicles, so the 4X4
# patterns must be tested before the front/rear ones or two thirds of the 4x4
# inventory would be filed as two-wheel drive.
_DRIVETRAIN_RULES: tuple[tuple[tuple[str, ...], Drivetrain], ...] = (
    (("4X4", "FOUR BY FOUR", "4WD", "FOUR WHEEL"), Drivetrain.FOUR_WHEEL_DRIVE),
    (("ALL WHEEL", "ALL-WHEEL", "AWD"), Drivetrain.ALL_WHEEL_DRIVE),
    (("FRONT WHEEL", "FRONT-WHEEL", "FWD"), Drivetrain.FRONT_WHEEL_DRIVE),
    (("REAR WHEEL", "REAR-WHEEL", "RWD", "4X2", "TWO WHEEL", "2WD"), Drivetrain.REAR_WHEEL_DRIVE),
)


def normalize_drivetrain(value: str | None) -> Drivetrain | None:
    """Classify Copart's free-text drivetrain."""
    text = clean_text(value)
    if text is None:
        return None
    upper = text.upper()
    for patterns, drivetrain in _DRIVETRAIN_RULES:
        if any(pattern in upper for pattern in patterns):
            return drivetrain
    return Drivetrain.OTHER


_RUN_CONDITION_BY_TEXT = {
    "RUN & DRIVE VERIFIED": RunCondition.RUN_AND_DRIVE,
    "RUN AND DRIVE VERIFIED": RunCondition.RUN_AND_DRIVE,
    "VEHICLE STARTS": RunCondition.STARTS,
}


def normalize_run_condition(value: str | None) -> RunCondition:
    text = clean_text(value)
    if text is None:
        return RunCondition.UNKNOWN
    return _RUN_CONDITION_BY_TEXT.get(text.upper(), RunCondition.UNKNOWN)


def normalize_has_keys(value: str | None) -> bool | None:
    """YES/NO map to a boolean; Copart's other codes (e.g. EXM) stay unknown."""
    text = clean_text(value)
    if text is None:
        return None
    upper = text.upper()
    if upper == "YES":
        return True
    if upper == "NO":
        return False
    return None


_ODOMETER_BRANDS = {
    "A": OdometerBrand.ACTUAL,
    "N": OdometerBrand.NOT_ACTUAL,
    "E": OdometerBrand.EXEMPT,
}


def normalize_odometer_brand(value: str | None) -> OdometerBrand:
    text = clean_text(value)
    if text is None:
        return OdometerBrand.UNKNOWN
    return _ODOMETER_BRANDS.get(text.upper(), OdometerBrand.UNKNOWN)


# Copart uses ~125 ownership-document codes.  Only those whose meaning Copart
# documents are mapped; the rest keep their raw code and an OTHER category
# rather than being guessed at, so nothing here is fabricated.
TITLE_CODES: dict[str, tuple[TitleCategory, str]] = {
    "CT": (TitleCategory.CLEAN, "Clear Title"),
    "ST": (TitleCategory.SALVAGE, "Salvage Title"),
    "SC": (TitleCategory.SALVAGE, "Salvage Certificate"),
    "RB": (TitleCategory.REBUILT, "Rebuildable"),
    "CD": (TitleCategory.NON_REPAIRABLE, "Certificate of Destruction"),
    "NR": (TitleCategory.NON_REPAIRABLE, "Non-Repairable"),
    "BS": (TitleCategory.BILL_OF_SALE, "Bill of Sale"),
    "DV": (TitleCategory.DEALER, "Dealer Vehicle"),
    "AQ": (TitleCategory.OTHER, "Acquisition"),
}


def normalize_title(code: str | None) -> tuple[str | None, TitleCategory, str | None]:
    """Return the raw code, its category, and a label when the code is documented."""
    text = clean_text(code)
    if text is None:
        return None, TitleCategory.OTHER, None
    upper = text.upper()
    category, label = TITLE_CODES.get(upper, (TitleCategory.OTHER, None))
    return upper, category, label


def normalize_damage(value: str | None) -> str | None:
    text = clean_text(value)
    return text.upper() if text else None
