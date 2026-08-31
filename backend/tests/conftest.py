"""Shared fixtures.

The inventory fixture is a small hand-built set rather than a slice of the real
export: it fixes every attribute under test, including the bid amounts that
Copart withholds from the public export, so price behaviour stays testable.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

import pytest

from app.conversation.state import InMemoryConversationStore
from app.domain.enums import (
    Drivetrain,
    FuelType,
    OdometerBrand,
    RunCondition,
    TitleCategory,
    Transmission,
    VehicleType,
)
from app.domain.vehicle import Vehicle
from app.nlu.rules import RuleBasedFilterExtractor
from app.search.sqlite_repository import SqliteVehicleRepository
from app.services.search_service import ConversationalSearchService


def make_vehicle(lot_number: str, **overrides: object) -> Vehicle:
    defaults: dict[str, object] = {
        "year": 2018,
        "make": "TOYOTA",
        "model": "CAMRY",
        "vehicle_type": VehicleType.SEDAN,
        "odometer": 80_000,
        "odometer_brand": OdometerBrand.ACTUAL,
        "primary_damage": "FRONT END",
        "title_code": "CT",
        "title_category": TitleCategory.CLEAN,
        "title_label": "Clear Title",
        "has_keys": True,
        "run_condition": RunCondition.RUN_AND_DRIVE,
        "drivetrain": Drivetrain.FRONT_WHEEL_DRIVE,
        "transmission": Transmission.AUTOMATIC,
        "fuel_type": FuelType.GAS,
        "current_bid_usd": 10_000.0,
        "repair_cost_usd": 4_000.0,
        "sale_date": date(2026, 9, 1),
        "location_state": "FL",
        "location_city": "MIAMI",
    }
    return Vehicle(lot_number=lot_number, **(defaults | overrides))


INVENTORY: tuple[Vehicle, ...] = (
    make_vehicle("1001", year=2019, current_bid_usd=12_000, odometer=60_000),
    make_vehicle("1002", year=2021, current_bid_usd=18_000, odometer=30_000),
    make_vehicle("1003", year=2022, current_bid_usd=22_000, odometer=15_000, location_state="TX"),
    make_vehicle(
        "1004",
        year=2016,
        current_bid_usd=7_500,
        odometer=140_000,
        title_code="ST",
        title_category=TitleCategory.SALVAGE,
        title_label="Salvage Title",
        primary_damage="HAIL",
    ),
    make_vehicle("2001", make="HONDA", model="ACCORD", year=2020, current_bid_usd=14_000),
    make_vehicle(
        "2002",
        make="HONDA",
        model="CIVIC",
        year=2023,
        current_bid_usd=19_500,
        odometer=12_000,
        transmission=Transmission.MANUAL,
    ),
    make_vehicle(
        "2003",
        make="HONDA",
        model="CRV",
        year=2017,
        current_bid_usd=9_000,
        vehicle_type=VehicleType.SUV,
        drivetrain=Drivetrain.ALL_WHEEL_DRIVE,
        location_state="TX",
    ),
    make_vehicle(
        "3001",
        make="FORD",
        model="F150",
        year=2015,
        current_bid_usd=11_000,
        odometer=190_000,
        vehicle_type=VehicleType.PICKUP,
        fuel_type=FuelType.DIESEL,
        drivetrain=Drivetrain.FOUR_WHEEL_DRIVE,
        title_code="ST",
        title_category=TitleCategory.SALVAGE,
        title_label="Salvage Title",
        run_condition=RunCondition.STARTS,
        has_keys=False,
        primary_damage="WATER/FLOOD",
        location_state="GA",
    ),
    make_vehicle(
        "3002",
        make="TESLA",
        model="MODEL 3",
        year=2022,
        current_bid_usd=24_000,
        odometer=25_000,
        fuel_type=FuelType.ELECTRIC,
        drivetrain=Drivetrain.REAR_WHEEL_DRIVE,
        secondary_damage="HAIL",
        location_state="CA",
    ),
    # A lot with the gaps the real public export has: no bid, no odometer, no year.
    make_vehicle(
        "4001",
        make="NISSAN",
        model="ALTIMA",
        year=None,
        odometer=None,
        current_bid_usd=None,
        repair_cost_usd=None,
        run_condition=RunCondition.UNKNOWN,
        has_keys=None,
        title_category=TitleCategory.OTHER,
        title_code="BP",
        title_label=None,
    ),
)


@pytest.fixture
def repository() -> Iterator[SqliteVehicleRepository]:
    repo = SqliteVehicleRepository.in_memory(INVENTORY)
    yield repo
    repo.close()


@pytest.fixture
def store() -> InMemoryConversationStore:
    return InMemoryConversationStore()


@pytest.fixture
def service(
    repository: SqliteVehicleRepository, store: InMemoryConversationStore
) -> ConversationalSearchService:
    return ConversationalSearchService(
        repository=repository,
        extractor=RuleBasedFilterExtractor(),
        store=store,
        page_size=20,
    )
