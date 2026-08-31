"""SQLite-backed inventory search.

Filters compile to a parameterised WHERE clause; ranking and pagination happen
in SQL so results stay correct across pages.  Nothing here knows that a
conversation produced the filters.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.domain.filters import SearchFilters, SortOrder
from app.domain.text import search_key
from app.domain.vehicle import Vehicle
from app.ingest.database import (
    VEHICLE_COLUMNS,
    connect,
    create_schema,
    replace_vehicles,
)
from app.search.ranking import order_by_clause
from app.search.repository import SearchPage, Vocabulary

_SELECT_COLUMNS = ", ".join(VEHICLE_COLUMNS)

# Columns an export may simply not populate -- either because a filter can bound
# them or because the UI shows them.  Emptiness is measured, never assumed.
NULLABLE_COLUMNS: tuple[str, ...] = (
    "current_bid_usd",
    "buy_it_now_usd",
    "estimated_retail_value_usd",
    "repair_cost_usd",
    "odometer",
    "year",
    "vin",
    "image_url",
)


def _in_clause(column: str, values: Sequence[Any]) -> tuple[str, list[Any]]:
    placeholders = ", ".join("?" * len(values))
    return f"{column} IN ({placeholders})", list(values)


def build_where(filters: SearchFilters) -> tuple[str, list[Any]]:
    """Compile filters into a WHERE clause and its bound parameters."""
    clauses: list[str] = []
    params: list[Any] = []

    def add(clause: str, values: Iterable[Any] = ()) -> None:
        clauses.append(clause)
        params.extend(values)

    if filters.makes:
        clause, values = _in_clause("make_key", [search_key(m) for m in filters.makes])
        add(clause, values)
    if filters.models:
        clause, values = _in_clause("model_key", [search_key(m) for m in filters.models])
        add(clause, values)

    for column, bound in (
        ("year", filters.min_year),
        ("current_bid_usd", filters.min_price_usd),
        ("odometer", filters.min_odometer),
        ("repair_cost_usd", filters.min_repair_cost_usd),
    ):
        if bound is not None:
            add(f"{column} >= ?", [bound])

    for column, bound in (
        ("year", filters.max_year),
        ("current_bid_usd", filters.max_price_usd),
        ("odometer", filters.max_odometer),
        ("repair_cost_usd", filters.max_repair_cost_usd),
    ):
        if bound is not None:
            add(f"{column} <= ?", [bound])

    for column, values in (
        ("title_category", filters.title_categories),
        ("vehicle_type", filters.vehicle_types),
        ("fuel_type", filters.fuel_types),
        ("transmission", filters.transmissions),
        ("drivetrain", filters.drivetrains),
        ("location_state", filters.locations),
    ):
        if values:
            clause, bound_values = _in_clause(column, [str(v) for v in values])
            add(clause, bound_values)

    if filters.damage_types:
        # A lot matches if the damage appears as either its primary or secondary damage.
        placeholders = ", ".join("?" * len(filters.damage_types))
        add(
            f"(primary_damage IN ({placeholders}) OR secondary_damage IN ({placeholders}))",
            list(filters.damage_types) * 2,
        )

    if filters.run_and_drive is not None:
        add(
            "run_condition = 'run_and_drive'"
            if filters.run_and_drive
            else "run_condition != 'run_and_drive'"
        )
    if filters.has_keys is not None:
        add("has_keys = ?", [1 if filters.has_keys else 0])

    where = " AND ".join(clauses) if clauses else "1=1"
    return where, params


def _dsn_for(database_path: Path | str) -> str:
    """Resolve a connection string that several threads can share.

    A plain `:memory:` database is private to the connection that opened it,
    which breaks as soon as a request is served from a worker thread.  Naming
    the in-memory database and enabling shared cache gives every thread the same
    one, matching how a file-backed database already behaves.
    """
    if str(database_path) == ":memory:":
        return f"file:copart-{uuid4().hex}?mode=memory&cache=shared"
    return str(database_path)


class SqliteVehicleRepository:
    """`VehicleRepository` over a SQLite file (or `:memory:` for tests).

    SQLite connections cannot cross threads and the API serves sync handlers from
    a threadpool, so each thread gets its own connection.  The writer connection
    is retained for the lifetime of the repository, which is what keeps a
    shared-cache in-memory database alive.
    """

    def __init__(self, database_path: Path | str) -> None:
        self._dsn = _dsn_for(database_path)
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._lock = threading.Lock()
        self._writer = self._new_connection()
        self._writer.execute("PRAGMA journal_mode=WAL")
        create_schema(self._writer)
        self._vocabulary: Vocabulary | None = None
        self._unavailable: frozenset[str] | None = None

    def _new_connection(self) -> sqlite3.Connection:
        connection = connect(self._dsn)
        with self._lock:
            self._connections.append(connection)
        return connection

    @property
    def _connection(self) -> sqlite3.Connection:
        existing: sqlite3.Connection | None = getattr(self._local, "connection", None)
        if existing is None:
            existing = self._new_connection()
            self._local.connection = existing
        return existing

    @classmethod
    def in_memory(cls, vehicles: Iterable[Vehicle] = ()) -> SqliteVehicleRepository:
        repository = cls(":memory:")
        repository.replace_all(vehicles)
        return repository

    def replace_all(self, vehicles: Iterable[Vehicle]) -> int:
        count = replace_vehicles(self._writer, vehicles)
        self._vocabulary = None
        self._unavailable = None
        return count

    def close(self) -> None:
        with self._lock:
            connections, self._connections = self._connections, []
        for connection in connections:
            connection.close()

    def search(
        self,
        filters: SearchFilters,
        *,
        limit: int = 20,
        offset: int = 0,
        sort: SortOrder = SortOrder.RELEVANCE,
    ) -> SearchPage:
        where, params = build_where(filters)
        total = self._count_where(where, params)
        rows = self._connection.execute(
            f"SELECT {_SELECT_COLUMNS} FROM vehicles WHERE {where} "
            f"ORDER BY {order_by_clause(sort)} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return SearchPage(
            vehicles=[_to_vehicle(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def count(self, filters: SearchFilters) -> int:
        where, params = build_where(filters)
        return self._count_where(where, params)

    def total_inventory(self) -> int:
        return self._count_where("1=1", [])

    def vocabulary(self) -> Vocabulary:
        if self._vocabulary is None:
            self._vocabulary = self._build_vocabulary()
        return self._vocabulary

    def unavailable_fields(self) -> frozenset[str]:
        """Columns that are null on every lot in this export.

        Derived rather than hardcoded: Copart's public export withholds bids,
        but a member export that includes them makes the warning disappear on
        its own.
        """
        if self._unavailable is None:
            missing = {
                column
                for column in NULLABLE_COLUMNS
                if self._connection.execute(
                    f"SELECT COUNT({column}) AS n FROM vehicles"
                ).fetchone()["n"]
                == 0
            }
            self._unavailable = frozenset(missing)
        return self._unavailable

    def _count_where(self, where: str, params: Sequence[Any]) -> int:
        row = self._connection.execute(
            f"SELECT COUNT(*) AS n FROM vehicles WHERE {where}", list(params)
        ).fetchone()
        return int(row["n"])

    def _build_vocabulary(self) -> Vocabulary:
        models_by_make: dict[str, set[str]] = {}
        makes: set[str] = set()
        models: set[str] = set()
        for row in self._connection.execute(
            "SELECT DISTINCT make, model FROM vehicles WHERE make IS NOT NULL"
        ):
            make = str(row["make"])
            makes.add(make)
            model = row["model"]
            if model:
                models.add(str(model))
                models_by_make.setdefault(make, set()).add(str(model))

        damages = {
            str(row["primary_damage"])
            for row in self._connection.execute(
                "SELECT DISTINCT primary_damage FROM vehicles WHERE primary_damage IS NOT NULL"
            )
        }
        states = {
            str(row["location_state"])
            for row in self._connection.execute(
                "SELECT DISTINCT location_state FROM vehicles WHERE location_state IS NOT NULL"
            )
        }
        return Vocabulary(
            makes=frozenset(makes),
            models=frozenset(models),
            models_by_make={k: frozenset(v) for k, v in models_by_make.items()},
            damage_types=frozenset(damages),
            states=frozenset(states),
        )


def _to_vehicle(row: sqlite3.Row) -> Vehicle:
    payload = dict(row)
    if payload.get("has_keys") is not None:
        payload["has_keys"] = bool(payload["has_keys"])
    return Vehicle.model_validate(payload)
