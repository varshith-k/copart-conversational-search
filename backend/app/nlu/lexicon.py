"""Phrases a shopper uses, mapped to the values that exist in the inventory.

Kept as data rather than code so the rule extractor stays small, and so adding a
synonym never means touching parsing logic.
"""

from __future__ import annotations

from app.domain.enums import Drivetrain, FuelType, TitleCategory, Transmission, VehicleType

# --- Categorical vocabularies -------------------------------------------------
# Longer phrases are matched first, so "all wheel drive" wins over "wheel".

TRANSMISSION_PHRASES: dict[str, Transmission] = {
    "automatic transmission": Transmission.AUTOMATIC,
    "automatic": Transmission.AUTOMATIC,
    "auto": Transmission.AUTOMATIC,
    "manual transmission": Transmission.MANUAL,
    "stick shift": Transmission.MANUAL,
    "manual": Transmission.MANUAL,
    "stick": Transmission.MANUAL,
}

FUEL_PHRASES: dict[str, FuelType] = {
    "flex fuel": FuelType.FLEX_FUEL,
    "flexible fuel": FuelType.FLEX_FUEL,
    "natural gas": FuelType.NATURAL_GAS,
    "plug in hybrid": FuelType.HYBRID,
    "hybrid": FuelType.HYBRID,
    "electric": FuelType.ELECTRIC,
    "ev": FuelType.ELECTRIC,
    "diesel": FuelType.DIESEL,
    "gasoline": FuelType.GAS,
    "petrol": FuelType.GAS,
    "gas": FuelType.GAS,
}

DRIVETRAIN_PHRASES: dict[str, Drivetrain] = {
    "all wheel drive": Drivetrain.ALL_WHEEL_DRIVE,
    "all-wheel drive": Drivetrain.ALL_WHEEL_DRIVE,
    "awd": Drivetrain.ALL_WHEEL_DRIVE,
    "four wheel drive": Drivetrain.FOUR_WHEEL_DRIVE,
    "4 wheel drive": Drivetrain.FOUR_WHEEL_DRIVE,
    "4wd": Drivetrain.FOUR_WHEEL_DRIVE,
    "4x4": Drivetrain.FOUR_WHEEL_DRIVE,
    "front wheel drive": Drivetrain.FRONT_WHEEL_DRIVE,
    "fwd": Drivetrain.FRONT_WHEEL_DRIVE,
    "rear wheel drive": Drivetrain.REAR_WHEEL_DRIVE,
    "rwd": Drivetrain.REAR_WHEEL_DRIVE,
}

TITLE_PHRASES: dict[str, TitleCategory] = {
    "clean title": TitleCategory.CLEAN,
    "clear title": TitleCategory.CLEAN,
    "clean titles": TitleCategory.CLEAN,
    "salvage title": TitleCategory.SALVAGE,
    "salvage certificate": TitleCategory.SALVAGE,
    "salvage": TitleCategory.SALVAGE,
    "rebuildable": TitleCategory.REBUILT,
    "rebuilt title": TitleCategory.REBUILT,
    "rebuilt": TitleCategory.REBUILT,
    "non repairable": TitleCategory.NON_REPAIRABLE,
    "non-repairable": TitleCategory.NON_REPAIRABLE,
    "certificate of destruction": TitleCategory.NON_REPAIRABLE,
    "parts only": TitleCategory.NON_REPAIRABLE,
    "bill of sale": TitleCategory.BILL_OF_SALE,
}

VEHICLE_TYPE_PHRASES: dict[str, VehicleType] = {
    "sport utility": VehicleType.SUV,
    "crossover": VehicleType.SUV,
    "suv": VehicleType.SUV,
    "suvs": VehicleType.SUV,
    "pickup truck": VehicleType.PICKUP,
    "pickups": VehicleType.PICKUP,
    "pickup": VehicleType.PICKUP,
    "box truck": VehicleType.TRUCK,
    "semi truck": VehicleType.TRUCK,
    "sedans": VehicleType.SEDAN,
    "sedan": VehicleType.SEDAN,
    "minivan": VehicleType.VAN,
    "mini van": VehicleType.VAN,
    "cargo van": VehicleType.VAN,
    "vans": VehicleType.VAN,
    "van": VehicleType.VAN,
    "coupes": VehicleType.COUPE,
    "coupe": VehicleType.COUPE,
    "hatchbacks": VehicleType.HATCHBACK,
    "hatchback": VehicleType.HATCHBACK,
    "wagons": VehicleType.WAGON,
    "wagon": VehicleType.WAGON,
    "convertibles": VehicleType.CONVERTIBLE,
    "convertible": VehicleType.CONVERTIBLE,
    "motorcycles": VehicleType.MOTORCYCLE,
    "motorcycle": VehicleType.MOTORCYCLE,
    "motorbike": VehicleType.MOTORCYCLE,
    "atv": VehicleType.ATV,
    "four wheeler": VehicleType.ATV,
    "motorhome": VehicleType.RV,
    "motor home": VehicleType.RV,
    "rv": VehicleType.RV,
    "trailer": VehicleType.TRAILER,
    "bus": VehicleType.BUS,
    "boat": VehicleType.BOAT,
}

# A phrase can legitimately cover several stored damage values.
DAMAGE_PHRASES: dict[str, tuple[str, ...]] = {
    "front end": ("FRONT END",),
    "front-end": ("FRONT END",),
    "front damage": ("FRONT END",),
    "rear end": ("REAR END",),
    "rear-end": ("REAR END",),
    "rear damage": ("REAR END",),
    "side damage": ("SIDE",),
    "hail damage": ("HAIL",),
    "hail": ("HAIL",),
    "flood damage": ("WATER/FLOOD",),
    "water damage": ("WATER/FLOOD",),
    "flood": ("WATER/FLOOD",),
    "flooded": ("WATER/FLOOD",),
    "fire damage": ("BURN", "BURN - ENGINE", "BURN - INTERIOR"),
    "burned": ("BURN", "BURN - ENGINE", "BURN - INTERIOR"),
    "burnt": ("BURN", "BURN - ENGINE", "BURN - INTERIOR"),
    "burn": ("BURN", "BURN - ENGINE", "BURN - INTERIOR"),
    "rolled over": ("ROLLOVER",),
    "rollover": ("ROLLOVER",),
    "vandalized": ("VANDALISM",),
    "vandalism": ("VANDALISM",),
    "mechanical": ("MECHANICAL",),
    "minor damage": ("MINOR DENT/SCRATCHES",),
    "minor dents": ("MINOR DENT/SCRATCHES",),
    "scratches": ("MINOR DENT/SCRATCHES",),
    "dents": ("MINOR DENT/SCRATCHES",),
    "normal wear": ("NORMAL WEAR",),
    "all over": ("ALL OVER",),
    "undercarriage": ("UNDERCARRIAGE",),
    "roof damage": ("TOP/ROOF",),
    "stripped": ("STRIPPED",),
    "frame damage": ("FRAME DAMAGE",),
}

# --- Locations ----------------------------------------------------------------

US_STATES: dict[str, str] = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "district of columbia": "DC", "florida": "FL", "georgia": "GA", "hawaii": "HI",
    "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}

CANADIAN_PROVINCES: dict[str, str] = {
    "alberta": "AB", "british columbia": "BC", "manitoba": "MB",
    "new brunswick": "NB", "newfoundland": "NL", "nova scotia": "NS",
    "ontario": "ON", "quebec": "QC", "saskatchewan": "SK",
}

LOCATION_NAMES: dict[str, str] = {**US_STATES, **CANADIAN_PROVINCES}
LOCATION_CODES: frozenset[str] = frozenset(LOCATION_NAMES.values())

# --- Makes --------------------------------------------------------------------
# Shopper nicknames.  Copart's own spelling variants (CHEVY, TOYT, "LINC -
# LINCOLN") are folded during ingestion instead -- see ingest.normalize.

MAKE_ALIASES: dict[str, str] = {
    "chevy": "CHEVROLET",
    "vw": "VOLKSWAGEN",
    "mercedes": "MERCEDES-BENZ",
    "benz": "MERCEDES-BENZ",
    "bimmer": "BMW",
    "beemer": "BMW",
}

# --- Conversational control language ------------------------------------------

RESET_PHRASES: tuple[str, ...] = (
    "start over",
    "start again",
    "reset",
    "clear everything",
    "clear all filters",
    "clear all",
    "forget everything",
    "new search",
    "from scratch",
)

# Verbs that signal "take this constraint away", paired with the nouns below.
REMOVAL_CUES: tuple[str, ...] = (
    "remove",
    "forget",
    "drop",
    "clear",
    "ignore",
    "get rid of",
    "no longer",
    "don't care about",
    "dont care about",
    "do not care about",
    "doesn't matter",
    "doesnt matter",
    "no preference on",
    "not fussed about",
    "any",
    "no",
)

# Noun -> filter group name (see app.domain.filters.FILTER_GROUPS).
FILTER_NOUNS: dict[str, str] = {
    "price limit": "price",
    "price restriction": "price",
    "price cap": "price",
    "price": "price",
    "budget": "price",
    "bid": "price",
    "cost": "price",
    "mileage limit": "mileage",
    "mileage": "mileage",
    "miles": "mileage",
    "odometer": "mileage",
    "year limit": "year",
    "year restriction": "year",
    "year": "year",
    "repair cost": "repair_cost",
    "make": "make",
    "brand": "make",
    "manufacturer": "make",
    "model": "model",
    "title": "title",
    "damage": "damage",
    "body style": "vehicle_type",
    "vehicle type": "vehicle_type",
    "fuel": "fuel",
    "transmission": "transmission",
    "drivetrain": "drivetrain",
    "location": "location",
    "state": "location",
}

# Cues that mean "replace what is there" rather than "add to it".
REPLACEMENT_CUES: tuple[str, ...] = (
    "actually",
    "instead",
    "make it",
    "make that",
    "change to",
    "change it to",
    "switch to",
    "rather",
    "only show",
    "just show",
)

ADDITION_CUES: tuple[str, ...] = (
    "include",
    "also",
    "as well",
    "too",
    "add",
    "plus",
    "along with",
    "and also",
)
