#!/usr/bin/env python3
"""Import a Copart lot export into the application's SQLite inventory.

    python scripts/import_copart.py data/copart_sales.csv.gz

Accepts plain or gzipped CSV.  Rows are validated and normalized; lots already
present are replaced, so re-running against a newer export refreshes inventory.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.ingest.copart_csv import CopartInventoryLoader  # noqa: E402
from app.ingest.database import connect, count_vehicles, create_schema, replace_vehicles  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_path", type=Path, help="Copart export (.csv or .csv.gz)")
    parser.add_argument(
        "--database",
        type=Path,
        default=settings.database_path,
        help=f"SQLite destination (default: {settings.database_path})",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Drop existing lots before importing",
    )
    args = parser.parse_args(argv)

    if not args.csv_path.exists():
        parser.error(f"export not found: {args.csv_path}")

    args.database.parent.mkdir(parents=True, exist_ok=True)
    connection = connect(args.database)
    try:
        create_schema(connection)
        if args.truncate:
            connection.execute("DELETE FROM vehicles")
            connection.commit()

        loader = CopartInventoryLoader(args.csv_path)
        report = loader.report_template()
        replace_vehicles(connection, loader.iter_vehicles(report))

        print(f"source   : {args.csv_path}")
        print(f"database : {args.database}")
        print(report.summary())
        print(f"total lots in database: {count_vehicles(connection)}")
    finally:
        connection.close()

    return 1 if report.imported == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
