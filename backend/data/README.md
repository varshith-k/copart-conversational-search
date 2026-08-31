# Inventory data

This directory is **empty in version control**. The dataset is downloaded on setup:

```bash
python scripts/fetch_copart_data.py     # -> copart_sales.csv.gz  (~26k lots, 1.7 MB)
python scripts/import_copart.py data/copart_sales.csv.gz
```

The Copart dataset is published by a third party under terms that permit research and
non-commercial *use*; it is not vendored here, so this repository redistributes nothing
that is not its own.

## Provenance

Copart publishes its full lot export to members behind a login. The slices used here
come from the publicly released daily sample of the **Copart Salvage Vehicle Auction
Dataset** (<https://github.com/rebrowser/copart-dataset>), offered free for research and
non-commercial use with attribution. This project is a non-commercial take-home exercise
and attributes the source here and in the top-level README.

The fetch script queries the source repository for whichever daily slices it currently
publishes (a rolling 30-day window), merges them, and de-duplicates by lot number — so
it keeps working as that window moves, and the exact lot count will drift over time.

## Withheld fields

Nine columns are paid-tier and are published as the literal `[PREMIUM]`:

    vin, estRetailValue, highBid, buyItNowPrice,
    imageThumbnail, imageUrl, sellerName, listingUrl

The importer maps every one of them to `NULL`. No value is inferred, estimated or
synthesised to fill the gap, so **all price/bid filtering matches zero lots against this
dataset** — see "Price data" in the top-level README.

`lot_url` is the one derived field: it is built from the lot number using Copart's public
`/lot/{id}` URL pattern, not read from the export.

## Other source quirks preserved as-is

- `repairCost` is `0` on ~28% of lots, which means Copart published no repair estimate
  rather than a genuine $0. The value is imported verbatim rather than reinterpreted as
  `NULL`.
- `saleTitleType` uses ~125 ownership-document codes. Only the nine Copart documents are
  given a category and label; the rest keep their raw code under the `other` category.
- Makes arrive in several spellings (`CHEVY`, `CHEV`, `TOYT`, `HOND`, `MERCEDES BENZ`,
  `LINC - LINCOLN`). Ingestion folds these onto one canonical name per manufacturer.

## Using a different export

Any Copart export with recognisable headers works — columns are matched by a normalized
alias (`lotId`, `lot_number`, `Lot Number` all resolve), so a newer or differently
formatted export can be dropped in:

    python scripts/import_copart.py path/to/newer_export.csv --truncate
