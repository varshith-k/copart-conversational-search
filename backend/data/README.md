# Inventory data

`copart_sales.csv.gz` — 25,975 unique Copart lots (30 daily export slices,
2026-07-18 → 2026-08-16, deduplicated by lot number). Gzipped to keep the
repository small; the importer reads `.csv` and `.csv.gz` identically.

## Provenance

Copart publishes its full lot export to members behind a login. The slices here
come from the publicly-released daily sample of the **Copart Salvage Vehicle
Auction Dataset** (<https://github.com/rebrowser/copart-dataset>), which is
offered free for research and non-commercial use with attribution. This project
is a non-commercial take-home exercise and attributes the source here and in the
top-level README.

## Withheld fields

Nine columns are paid-tier and are published as the literal `[PREMIUM]`:

    vin, estRetailValue, highBid, buyItNowPrice,
    imageThumbnail, imageUrl, sellerName, listingUrl

The importer maps every one of them to `NULL`. No value is inferred, estimated
or synthesised to fill the gap, so **all price/bid filtering matches zero lots
against this dataset** — see "Price data" in the top-level README.

`lot_url` is the one derived field: it is built from the lot number using
Copart's public `/lot/{id}` URL pattern, not read from the export.

## Other source quirks preserved as-is

- `repairCost` is `0` on ~28% of lots, which means Copart published no repair
  estimate rather than a genuine $0. The value is imported verbatim rather than
  reinterpreted as `NULL`.
- `saleTitleType` uses ~125 ownership-document codes. Only the nine Copart
  documents are given a category and label; the rest keep their raw code under
  the `other` category.

## Replacing the dataset

Any Copart export with recognisable headers works — columns are matched by a
normalized alias (`lotId`, `lot_number`, `Lot Number` all resolve), so a newer
or differently-formatted export can be dropped in:

    python scripts/import_copart.py path/to/newer_export.csv --truncate
