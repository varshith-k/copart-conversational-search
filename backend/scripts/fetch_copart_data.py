#!/usr/bin/env python3
"""Download the public Copart lot export that this project searches.

    python scripts/fetch_copart_data.py

Copart publishes its full lot export to members behind a login.  The slices used
here come from the publicly released daily sample of the Copart Salvage Vehicle
Auction Dataset (https://github.com/rebrowser/copart-dataset), free for research
and non-commercial use with attribution.

That project keeps a rolling window of daily files, so the exact dates available
change over time.  This script asks the repository what it currently has rather
than hardcoding filenames, merges every slice, de-duplicates by lot number, and
writes a single gzipped CSV the importer can read.

The dataset is not vendored into this repository -- it belongs to its publisher,
not to this project.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

CONTENTS_API = (
    "https://api.github.com/repos/rebrowser/copart-dataset/contents/auction-listings/data"
)
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "data" / "copart_sales.csv.gz"
LOT_ID_COLUMNS = ("lotId", "lot_number", "lotnumber")
TIMEOUT_SECONDS = 60


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "copart-search-demo"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        payload: bytes = response.read()
        return payload


def list_daily_exports() -> list[tuple[str, str]]:
    """Return (name, download_url) for each daily CSV currently published."""
    entries = json.loads(fetch(CONTENTS_API))
    if not isinstance(entries, list):
        raise RuntimeError(f"unexpected response from {CONTENTS_API}")
    csvs = [
        (entry["name"], entry["download_url"])
        for entry in entries
        if entry.get("type") == "file" and entry["name"].endswith(".csv")
    ]
    return sorted(csvs)


def lot_id_column(fieldnames: list[str]) -> str:
    for candidate in LOT_ID_COLUMNS:
        if candidate in fieldnames:
            return candidate
    raise RuntimeError(f"no lot-number column in {fieldnames[:8]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--output", type=Path, default=DEFAULT_OUTPUT, help=f"default: {DEFAULT_OUTPUT}"
    )
    parser.add_argument(
        "--days", type=int, default=0, help="only fetch the N most recent slices (0 = all)"
    )
    args = parser.parse_args(argv)

    try:
        available = list_daily_exports()
    except (urllib.error.URLError, OSError, RuntimeError) as exc:
        print(f"could not list the published exports: {exc}", file=sys.stderr)
        print(
            "Check network access, or supply your own Copart export and skip this step.",
            file=sys.stderr,
        )
        return 1

    if not available:
        print("the source repository published no CSV slices", file=sys.stderr)
        return 1
    if args.days > 0:
        available = available[-args.days :]

    lots: dict[str, dict[str, str]] = {}
    fieldnames: list[str] = []
    for index, (name, url) in enumerate(available, start=1):
        try:
            raw = fetch(url).decode("utf-8-sig")
        except (urllib.error.URLError, OSError) as exc:
            print(f"  [{index}/{len(available)}] {name}: skipped ({exc})", file=sys.stderr)
            continue
        reader = csv.DictReader(io.StringIO(raw))
        if reader.fieldnames is None:
            continue
        fieldnames = fieldnames or list(reader.fieldnames)
        key = lot_id_column(fieldnames)
        added = 0
        for row in reader:
            lot = (row.get(key) or "").strip()
            if lot and lot not in lots:
                lots[lot] = row
                added += 1
        print(f"  [{index}/{len(available)}] {name}: +{added} new lots")

    if not lots:
        print("no lots downloaded", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.output, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(lots.values())

    size_mb = args.output.stat().st_size / 1_000_000
    print(f"\n{len(lots):,} unique lots -> {args.output} ({size_mb:.1f} MB)")
    print(f"Next:  python scripts/import_copart.py {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
