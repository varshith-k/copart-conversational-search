"""SQLite storage for normalized inventory.

Plain SQL rather than an ORM: the query surface is a single filtered SELECT, and
keeping it explicit makes the index strategy visible -- which is the part that
has to change first when this moves to Postgres or OpenSearch.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path

from app.domain.text import search_key
from app.domain.vehicle import Vehicle

VEHICLE_COLUMNS: tuple[str, ...] = (
    "lot_number",
    "vin",
    "year",
    "make",
    "model",
    "model_detail",
    "trim",
    "body_style",
    "vehicle_type",
    "exterior_color",
    "odometer",
    "odometer_brand",
    "primary_damage",
    "secondary_damage",
    "title_code",
    "title_category",
    "title_label",
    "title_state",
    "has_keys",
    "run_condition",
    "engine",
    "cylinders",
    "drivetrain",
    "transmission",
    "fuel_type",
    "repair_cost_usd",
    "estimated_retail_value_usd",
    "current_bid_usd",
    "buy_it_now_usd",
    "sale_date",
    "sale_status",
    "yard_name",
    "location_city",
    "location_state",
    "location_zip",
    "location_country",
    "image_url",
)

# Written by ingestion, not part of the domain model: punctuation-folded keys
# that let make/model lookups stay index-backed.
DERIVED_COLUMNS: tuple[str, ...] = ("make_key", "model_key")

SCHEMA = """
CREATE TABLE IF NOT EXISTS vehicles (
    lot_number                 TEXT PRIMARY KEY,
    vin                        TEXT,
    year                       INTEGER,
    make                       TEXT NOT NULL,
    model                      TEXT,
    model_detail               TEXT,
    trim                       TEXT,
    body_style                 TEXT,
    vehicle_type               TEXT,
    exterior_color             TEXT,
    odometer                   INTEGER,
    odometer_brand             TEXT,
    primary_damage             TEXT,
    secondary_damage           TEXT,
    title_code                 TEXT,
    title_category             TEXT,
    title_label                TEXT,
    title_state                TEXT,
    has_keys                   INTEGER,
    run_condition              TEXT,
    engine                     TEXT,
    cylinders                  INTEGER,
    drivetrain                 TEXT,
    transmission               TEXT,
    fuel_type                  TEXT,
    repair_cost_usd            REAL,
    estimated_retail_value_usd REAL,
    current_bid_usd            REAL,
    buy_it_now_usd             REAL,
    sale_date                  TEXT,
    sale_status                TEXT,
    yard_name                  TEXT,
    location_city              TEXT,
    location_state             TEXT,
    location_zip               TEXT,
    location_country           TEXT,
    image_url                  TEXT,
    make_key                   TEXT NOT NULL,
    model_key                  TEXT
);

CREATE INDEX IF NOT EXISTS idx_vehicles_make_model ON vehicles (make_key, model_key);
CREATE INDEX IF NOT EXISTS idx_vehicles_year       ON vehicles (year);
CREATE INDEX IF NOT EXISTS idx_vehicles_bid        ON vehicles (current_bid_usd);
CREATE INDEX IF NOT EXISTS idx_vehicles_odometer   ON vehicles (odometer);
CREATE INDEX IF NOT EXISTS idx_vehicles_title      ON vehicles (title_category);
CREATE INDEX IF NOT EXISTS idx_vehicles_state      ON vehicles (location_state);
CREATE INDEX IF NOT EXISTS idx_vehicles_type       ON vehicles (vehicle_type);
CREATE INDEX IF NOT EXISTS idx_vehicles_fuel       ON vehicles (fuel_type);
CREATE INDEX IF NOT EXISTS idx_vehicles_trans      ON vehicles (transmission);
CREATE INDEX IF NOT EXISTS idx_vehicles_sale_date  ON vehicles (sale_date);
"""

# Bumped whenever the table or its derived columns change.  A database built
# by an older version is rebuilt from the export rather than half-migrated.
SCHEMA_VERSION = 1


def connect(path: Path | str) -> sqlite3.Connection:
    """Open a connection.

    `check_same_thread=False` disables sqlite3's owning-thread guard so the
    repository can close connections it handed to worker threads.  Isolation is
    still preserved: the repository gives every thread its own connection rather
    than sharing one.
    """
    target = str(path)
    connection = sqlite3.connect(
        target, uri=target.startswith("file:"), check_same_thread=False
    )
    connection.row_factory = sqlite3.Row
    return connection


def create_schema(connection: sqlite3.Connection) -> None:
    """Create the schema, discarding a table written by an older version."""
    current = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if current != SCHEMA_VERSION:
        connection.execute("DROP TABLE IF EXISTS vehicles")
    connection.executescript(SCHEMA)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    connection.commit()


def to_row(vehicle: Vehicle) -> tuple[object, ...]:
    payload = vehicle.model_dump(mode="json")
    values = [payload[column] for column in VEHICLE_COLUMNS]
    values.append(search_key(vehicle.make))
    values.append(search_key(vehicle.model) if vehicle.model else None)
    return tuple(values)


def replace_vehicles(connection: sqlite3.Connection, vehicles: Iterable[Vehicle]) -> int:
    """Upsert lots by lot number, so re-running an import refreshes in place."""
    columns = VEHICLE_COLUMNS + DERIVED_COLUMNS
    placeholders = ", ".join("?" * len(columns))
    statement = f"INSERT OR REPLACE INTO vehicles ({', '.join(columns)}) VALUES ({placeholders})"
    cursor = connection.executemany(statement, (to_row(vehicle) for vehicle in vehicles))
    connection.commit()
    return cursor.rowcount


def count_vehicles(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT COUNT(*) AS n FROM vehicles").fetchone()
    return int(row["n"])
