"""The internal inventory record.

Every field maps to a real column in Copart's lot export.  Fields the public
export withholds (VIN, bids, retail value, images) are typed optional and are
imported as `None` -- they are never synthesised.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.domain.enums import (
    Drivetrain,
    FuelType,
    OdometerBrand,
    RunCondition,
    TitleCategory,
    Transmission,
    VehicleType,
)

COPART_LOT_URL = "https://www.copart.com/lot/{lot_number}"


class Vehicle(BaseModel):
    """A single Copart lot, normalized for search."""

    model_config = ConfigDict(frozen=True)

    lot_number: str = Field(description="Copart lot number; primary key")
    vin: str | None = None

    year: int | None = None
    make: str = Field(description="Normalized manufacturer, e.g. TOYOTA")
    model: str | None = Field(default=None, description="Normalized model group, e.g. CAMRY")
    model_detail: str | None = Field(default=None, description="Copart's detailed model name")
    trim: str | None = None

    body_style: str | None = Field(default=None, description="Raw Copart body style text")
    vehicle_type: VehicleType | None = None
    exterior_color: str | None = None

    odometer: int | None = None
    odometer_brand: OdometerBrand = OdometerBrand.UNKNOWN

    primary_damage: str | None = None
    secondary_damage: str | None = None

    title_code: str | None = Field(default=None, description="Raw Copart ownership-document code")
    title_category: TitleCategory = TitleCategory.OTHER
    title_label: str | None = Field(
        default=None, description="Human label; None when the code's meaning is undocumented"
    )
    title_state: str | None = None

    has_keys: bool | None = None
    run_condition: RunCondition = RunCondition.UNKNOWN

    engine: str | None = None
    cylinders: int | None = None
    drivetrain: Drivetrain | None = None
    transmission: Transmission | None = None
    fuel_type: FuelType | None = None

    repair_cost_usd: float | None = None
    estimated_retail_value_usd: float | None = None
    current_bid_usd: float | None = None
    buy_it_now_usd: float | None = None

    sale_date: date | None = None
    sale_status: str | None = None

    yard_name: str | None = None
    location_city: str | None = None
    location_state: str | None = None
    location_zip: str | None = None
    location_country: str | None = None

    image_url: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def lot_url(self) -> str:
        """Canonical Copart lot page.

        Derived from the lot number using Copart's public URL pattern -- the
        export's own `listingUrl` column is withheld from the public sample.
        """
        return COPART_LOT_URL.format(lot_number=self.lot_number)
