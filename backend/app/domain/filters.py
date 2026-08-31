"""The typed search criteria that the whole system agrees on.

`SearchFilters` is the only thing the search layer ever sees.  Natural language
never reaches it directly: a turn produces a `FilterUpdate` describing a *change*
(set / add / remove), which conversation state merges into the active filters.
Keeping the delta separate from the state is what makes "include Accords too"
and "forget the price limit" expressible without re-stating the whole query.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.enums import (
    Drivetrain,
    FuelType,
    TitleCategory,
    Transmission,
    VehicleType,
)


class SortOrder(StrEnum):
    RELEVANCE = "relevance"
    YEAR_DESC = "year_desc"
    YEAR_ASC = "year_asc"
    ODOMETER_ASC = "odometer_asc"
    SALE_DATE_ASC = "sale_date_asc"


def _upper_unique(values: list[str]) -> list[str]:
    """Uppercase, trim and de-duplicate while preserving the order given."""
    seen: dict[str, None] = {}
    for value in values:
        cleaned = " ".join(value.split()).upper()
        if cleaned:
            seen.setdefault(cleaned, None)
    return list(seen)


class SearchFilters(BaseModel):
    """Active search criteria.

    Values inside a list field are OR-ed; separate fields are AND-ed.  So
    `makes=[TOYOTA, HONDA], max_year=2021` means "a Toyota or a Honda, and no
    newer than 2021".
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    makes: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)

    min_year: int | None = Field(default=None, ge=1900, le=2100)
    max_year: int | None = Field(default=None, ge=1900, le=2100)

    # Price filters target `current_bid_usd`.  Copart withholds bids from the
    # public export, so these validate and execute but match nothing against it.
    min_price_usd: float | None = Field(default=None, ge=0)
    max_price_usd: float | None = Field(default=None, ge=0)

    min_odometer: int | None = Field(default=None, ge=0)
    max_odometer: int | None = Field(default=None, ge=0)

    min_repair_cost_usd: float | None = Field(default=None, ge=0)
    max_repair_cost_usd: float | None = Field(default=None, ge=0)

    title_categories: list[TitleCategory] = Field(default_factory=list)
    damage_types: list[str] = Field(default_factory=list)
    vehicle_types: list[VehicleType] = Field(default_factory=list)
    fuel_types: list[FuelType] = Field(default_factory=list)
    transmissions: list[Transmission] = Field(default_factory=list)
    drivetrains: list[Drivetrain] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list, description="Two-letter state codes")

    run_and_drive: bool | None = None
    has_keys: bool | None = None

    # Bounded pairs, used to detect and repair contradictory updates.
    RANGE_PAIRS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("min_year", "max_year"),
        ("min_price_usd", "max_price_usd"),
        ("min_odometer", "max_odometer"),
        ("min_repair_cost_usd", "max_repair_cost_usd"),
    )

    @field_validator("makes", "models", "damage_types", mode="after")
    @classmethod
    def _normalize_text_list(cls, values: list[str]) -> list[str]:
        return _upper_unique(values)

    @field_validator("locations", mode="after")
    @classmethod
    def _normalize_states(cls, values: list[str]) -> list[str]:
        return _upper_unique(values)

    @model_validator(mode="after")
    def _dedupe_enum_lists(self) -> SearchFilters:
        enum_lists = (
            "title_categories",
            "vehicle_types",
            "fuel_types",
            "transmissions",
            "drivetrains",
        )
        for name in enum_lists:
            current = getattr(self, name)
            deduped = list(dict.fromkeys(current))
            if deduped != current:
                object.__setattr__(self, name, deduped)
        return self

    @property
    def is_empty(self) -> bool:
        return not self.active_fields()

    def active_fields(self) -> list[str]:
        """Names of fields the user has actually constrained."""
        empty = self.__class__()
        return [
            name
            for name in self.__class__.model_fields
            if getattr(self, name) != getattr(empty, name)
        ]

    def with_fields_cleared(self, names: Iterable[str]) -> SearchFilters:
        """Copy with the named fields reset to their empty value."""
        empty = self.__class__()
        payload = self.model_dump()
        for name in names:
            payload[name] = getattr(empty, name)
        return self.__class__(**payload)


# Conversational shorthand: users say "the price limit", not "max_price_usd".
# Every group name is also accepted anywhere a field name is.
FILTER_GROUPS: dict[str, tuple[str, ...]] = {
    "price": ("min_price_usd", "max_price_usd"),
    "year": ("min_year", "max_year"),
    "mileage": ("min_odometer", "max_odometer"),
    "repair_cost": ("min_repair_cost_usd", "max_repair_cost_usd"),
    "make": ("makes",),
    "model": ("models",),
    "title": ("title_categories",),
    "damage": ("damage_types",),
    "vehicle_type": ("vehicle_types",),
    "fuel": ("fuel_types",),
    "transmission": ("transmissions",),
    "drivetrain": ("drivetrains",),
    "location": ("locations",),
    "condition": ("run_and_drive", "has_keys"),
}


def expand_filter_names(names: Iterable[str]) -> list[str]:
    """Resolve a mix of field names and group names to concrete field names.

    Raises `ValueError` on anything that is neither, so a malformed LLM response
    fails loudly instead of silently dropping part of the user's request.
    """
    fields = SearchFilters.model_fields
    resolved: dict[str, None] = {}
    for name in names:
        key = name.strip().lower()
        if key in FILTER_GROUPS:
            for expanded in FILTER_GROUPS[key]:
                resolved.setdefault(expanded, None)
        elif key in fields:
            resolved.setdefault(key, None)
        else:
            raise ValueError(f"unknown filter name: {name!r}")
    return list(resolved)


class FilterUpdate(BaseModel):
    """A single turn's intended change to the active filters.

    Deliberately a delta rather than a full filter set: an extractor that only
    understood "under 20k" must not implicitly clear the make the user asked for
    three turns ago.
    """

    model_config = ConfigDict(extra="forbid")

    set_values: dict[str, Any] = Field(
        default_factory=dict, description="Fields to overwrite outright"
    )
    add_values: dict[str, list[Any]] = Field(
        default_factory=dict, description="Values to union into an existing list field"
    )
    remove_fields: list[str] = Field(
        default_factory=list, description="Field or group names to clear"
    )
    reset: bool = Field(default=False, description="Clear every active filter")

    @property
    def is_noop(self) -> bool:
        return not (self.set_values or self.add_values or self.remove_fields or self.reset)

    @model_validator(mode="after")
    def _validate_field_names(self) -> FilterUpdate:
        known = SearchFilters.model_fields
        for name in (*self.set_values, *self.add_values):
            if name not in known:
                raise ValueError(f"unknown filter field: {name!r}")
        expand_filter_names(self.remove_fields)
        return self
