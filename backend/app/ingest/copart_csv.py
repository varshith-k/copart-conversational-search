"""Reads a Copart lot export into validated `Vehicle` records.

Copart's export column names differ between the public feed, the member CSV
download and historical exports, so headers are matched by a normalized alias
rather than an exact string.  That keeps the importer working when an evaluator
drops in a newer export.
"""

from __future__ import annotations

import csv
import gzip
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from io import TextIOWrapper
from pathlib import Path
from typing import IO

from app.domain.vehicle import Vehicle
from app.ingest import normalize as norm

_NON_ALNUM = re.compile(r"[^a-z0-9]")

MIN_MODEL_YEAR = 1900
MAX_MODEL_YEAR = date.today().year + 2
MAX_PLAUSIBLE_ODOMETER = 2_000_000

# Domain field -> accepted source headers, compared after normalization
# (lowercased, non-alphanumerics stripped).
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "lot_number": ("lotid", "lotnumber", "lot"),
    "vin": ("vin",),
    "year": ("year", "modelyear"),
    "make": ("make",),
    "model_group": ("modelgroup", "model"),
    "model_detail": ("modeldetail", "modeldetails"),
    "trim": ("trim",),
    "body_style": ("bodystyle", "body"),
    "type_code": ("vehicletype", "typecode"),
    "exterior_color": ("exteriorcolor", "color"),
    "odometer": ("mileage", "odometer", "odometerreading"),
    "odometer_brand": ("odometerbrand", "odobrand"),
    "primary_damage": ("damagedescription", "primarydamage", "damage"),
    "secondary_damage": ("secondarydamage",),
    "title_code": ("saletitletype", "titletype", "titlecode"),
    "title_state": ("saletitlestate", "titlestate"),
    "has_keys": ("haskeys", "keys"),
    "run_condition": ("runsdrives", "runanddrive"),
    "engine": ("engine", "enginetype"),
    "cylinders": ("cylinders", "cylinder"),
    "drivetrain": ("drivetrain", "drive"),
    "transmission": ("transmission",),
    "fuel_type": ("fueltype", "fuel"),
    "repair_cost": ("repaircost", "estimatedrepaircost"),
    "retail_value": ("estretailvalue", "estimatedretailvalue", "retailvalue"),
    "current_bid": ("highbid", "currentbid", "bid"),
    "buy_it_now": ("buyitnowprice", "buyitnow"),
    "sale_date": ("saledate",),
    "sale_status": ("salestatus",),
    "yard_name": ("yardname", "yard"),
    "location_city": ("locationcity", "city"),
    "location_state": ("locationstate", "state"),
    "location_zip": ("locationzip", "zip", "zipcode"),
    "location_country": ("locationcountry", "country"),
    "image_url": ("imageurl", "image"),
}

REQUIRED_FIELDS = ("lot_number", "make")


@dataclass
class ImportReport:
    """Outcome counts for a single import run."""

    imported: int = 0
    skipped_missing_required: int = 0
    skipped_duplicate_lot: int = 0
    errors: int = 0
    error_samples: list[str] = field(default_factory=list)

    @property
    def total_rows(self) -> int:
        return (
            self.imported
            + self.skipped_missing_required
            + self.skipped_duplicate_lot
            + self.errors
        )

    def record_error(self, message: str) -> None:
        self.errors += 1
        if len(self.error_samples) < 5:
            self.error_samples.append(message)

    def summary(self) -> str:
        lines = [
            f"rows read      : {self.total_rows}",
            f"imported       : {self.imported}",
            f"duplicate lots : {self.skipped_duplicate_lot}",
            f"missing fields : {self.skipped_missing_required}",
            f"errors         : {self.errors}",
        ]
        lines += [f"  ! {sample}" for sample in self.error_samples]
        return "\n".join(lines)


def _normalize_header(header: str) -> str:
    return _NON_ALNUM.sub("", header.lower())


def _open_export(path: Path) -> IO[str]:
    if path.suffix == ".gz":
        return TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8-sig", newline="")
    return path.open(encoding="utf-8-sig", newline="")


class CopartInventoryLoader:
    """Streams a Copart CSV/CSV.GZ export as validated `Vehicle` records."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def report_template(self) -> ImportReport:
        """A fresh report for callers that consume `iter_vehicles` directly."""
        return ImportReport()

    def load(self) -> tuple[list[Vehicle], ImportReport]:
        report = ImportReport()
        vehicles: list[Vehicle] = []
        for vehicle in self.iter_vehicles(report):
            vehicles.append(vehicle)
        return vehicles, report

    def iter_vehicles(self, report: ImportReport) -> Iterator[Vehicle]:
        seen_lots: set[str] = set()
        with _open_export(self.path) as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError(f"{self.path} has no header row")
            columns = self._resolve_columns(reader.fieldnames)
            missing = [name for name in REQUIRED_FIELDS if name not in columns]
            if missing:
                raise ValueError(
                    f"{self.path} is missing required column(s) for: {', '.join(missing)}. "
                    f"Found headers: {', '.join(reader.fieldnames[:12])}"
                )

            for line_number, row in enumerate(reader, start=2):
                try:
                    vehicle = self._build_vehicle(row, columns)
                except Exception as exc:  # noqa: BLE001 - one bad row must not abort the import
                    report.record_error(f"line {line_number}: {exc}")
                    continue
                if vehicle is None:
                    report.skipped_missing_required += 1
                    continue
                if vehicle.lot_number in seen_lots:
                    report.skipped_duplicate_lot += 1
                    continue
                seen_lots.add(vehicle.lot_number)
                report.imported += 1
                yield vehicle

    def _resolve_columns(self, headers: list[str]) -> dict[str, str]:
        by_normalized = {_normalize_header(h): h for h in headers}
        resolved: dict[str, str] = {}
        for field_name, aliases in FIELD_ALIASES.items():
            for alias in aliases:
                if alias in by_normalized:
                    resolved[field_name] = by_normalized[alias]
                    break
        return resolved

    def _build_vehicle(self, row: dict[str, str], columns: dict[str, str]) -> Vehicle | None:
        def raw(name: str) -> str | None:
            column = columns.get(name)
            return row.get(column) if column else None

        lot_number = norm.clean_text(raw("lot_number"))
        make = norm.normalize_make(raw("make"))
        if not lot_number or not make:
            return None

        title_code, title_category, title_label = norm.normalize_title(raw("title_code"))

        return Vehicle(
            lot_number=lot_number,
            vin=norm.clean_text(raw("vin")),
            year=_bounded_year(norm.parse_int(raw("year"))),
            make=make,
            model=norm.normalize_model(raw("model_group"), raw("model_detail")),
            model_detail=norm.clean_text(raw("model_detail")),
            trim=norm.clean_text(raw("trim")),
            body_style=norm.clean_text(raw("body_style")),
            vehicle_type=norm.normalize_vehicle_type(raw("body_style"), raw("type_code")),
            exterior_color=norm.clean_text(raw("exterior_color")),
            odometer=_bounded_odometer(norm.parse_int(raw("odometer"))),
            odometer_brand=norm.normalize_odometer_brand(raw("odometer_brand")),
            primary_damage=norm.normalize_damage(raw("primary_damage")),
            secondary_damage=norm.normalize_damage(raw("secondary_damage")),
            title_code=title_code,
            title_category=title_category,
            title_label=title_label,
            title_state=norm.clean_text(raw("title_state")),
            has_keys=norm.normalize_has_keys(raw("has_keys")),
            run_condition=norm.normalize_run_condition(raw("run_condition")),
            engine=norm.clean_text(raw("engine")),
            cylinders=norm.parse_int(raw("cylinders")),
            drivetrain=norm.normalize_drivetrain(raw("drivetrain")),
            transmission=norm.normalize_transmission(raw("transmission")),
            fuel_type=norm.normalize_fuel_type(raw("fuel_type")),
            repair_cost_usd=_non_negative(norm.parse_float(raw("repair_cost"))),
            estimated_retail_value_usd=_non_negative(norm.parse_float(raw("retail_value"))),
            current_bid_usd=_non_negative(norm.parse_float(raw("current_bid"))),
            buy_it_now_usd=_non_negative(norm.parse_float(raw("buy_it_now"))),
            sale_date=norm.parse_date(raw("sale_date")),
            sale_status=norm.clean_text(raw("sale_status")),
            yard_name=norm.clean_text(raw("yard_name")),
            location_city=norm.clean_text(raw("location_city")),
            location_state=_state_code(norm.clean_text(raw("location_state"))),
            location_zip=norm.clean_text(raw("location_zip")),
            location_country=norm.clean_text(raw("location_country")),
            image_url=norm.clean_text(raw("image_url")),
        )


def _bounded_year(year: int | None) -> int | None:
    if year is None or not (MIN_MODEL_YEAR <= year <= MAX_MODEL_YEAR):
        return None
    return year


def _bounded_odometer(odometer: int | None) -> int | None:
    if odometer is None or odometer < 0 or odometer > MAX_PLAUSIBLE_ODOMETER:
        return None
    return odometer


def _non_negative(value: float | None) -> float | None:
    return None if value is None or value < 0 else value


def _state_code(value: str | None) -> str | None:
    return value.upper() if value else None


