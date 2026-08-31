"""SQLite-backed inventory search.

Filters compile to a parameterised WHERE clause; ranking and pagination happen
in SQL so results stay correct across pages.  Nothing here knows that a
conversation produced the filters.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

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


class SqliteVehicleRepository:
    """`VehicleRepository` over a SQLite file (or `:memory:` for tests)."""

    def __init__(self, database_path: Path | str) -> None:
        self._connection = connect(database_path)
        self._connection.execute("PRAGMA journal_mode=WAL")
        create_schema(self._connection)
        self._vocabulary: Vocabulary | None = None

    @classmethod
    def in_memory(cls, vehicles: Iterable[Vehicle] = ()) -> SqliteVehicleRepository:
        repository = cls(":memory:")
        repository.replace_all(vehicles)
        return repository

    def replace_all(self, vehicles: Iterable[Vehicle]) -> int:
        count = replace_vehicles(self._connection, vehicles)
        self._vocabulary = None
        return count

    def close(self) -> None:
        self._connection.close()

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
