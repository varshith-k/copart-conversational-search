"""Normalized vocabularies for Copart inventory attributes.

Copart's export uses free-text and coded values that vary in spelling and case
("Front-wheel drive", "FRONT WHEEL DRIVE", "4X4 W/REAR WHEEL DRV").  Search and
natural-language parsing both need a stable vocabulary, so ingestion maps the raw
values onto these enums while preserving the original text on the record.

`OTHER` means "a real value we could not confidently classify"; `None` means the
source export had no value at all.  The two are never conflated.
"""

from enum import StrEnum


class VehicleType(StrEnum):
    SEDAN = "sedan"
    SUV = "suv"
    PICKUP = "pickup"
    TRUCK = "truck"
    VAN = "van"
    COUPE = "coupe"
    HATCHBACK = "hatchback"
    WAGON = "wagon"
    CONVERTIBLE = "convertible"
    MOTORCYCLE = "motorcycle"
    ATV = "atv"
    BOAT = "boat"
    TRAILER = "trailer"
    BUS = "bus"
    RV = "rv"
    OTHER = "other"


class FuelType(StrEnum):
    GAS = "gas"
    DIESEL = "diesel"
    HYBRID = "hybrid"
    ELECTRIC = "electric"
    FLEX_FUEL = "flex_fuel"
    NATURAL_GAS = "natural_gas"
    OTHER = "other"


class Transmission(StrEnum):
    AUTOMATIC = "automatic"
    MANUAL = "manual"
    OTHER = "other"


class Drivetrain(StrEnum):
    FRONT_WHEEL_DRIVE = "fwd"
    REAR_WHEEL_DRIVE = "rwd"
    ALL_WHEEL_DRIVE = "awd"
    FOUR_WHEEL_DRIVE = "4wd"
    OTHER = "other"


class TitleCategory(StrEnum):
    """Bucket for Copart's ~125 ownership-document codes.

    Only codes whose meaning is documented by Copart are classified; anything
    else stays `OTHER` with its raw code preserved rather than being guessed at.
    """

    CLEAN = "clean"
    SALVAGE = "salvage"
    REBUILT = "rebuilt"
    NON_REPAIRABLE = "non_repairable"
    BILL_OF_SALE = "bill_of_sale"
    DEALER = "dealer"
    OTHER = "other"


class RunCondition(StrEnum):
    """Copart's lot condition code: how far the vehicle got under its own power."""

    RUN_AND_DRIVE = "run_and_drive"
    STARTS = "starts"
    UNKNOWN = "unknown"


class OdometerBrand(StrEnum):
    ACTUAL = "actual"
    NOT_ACTUAL = "not_actual"
    EXEMPT = "exempt"
    UNKNOWN = "unknown"
