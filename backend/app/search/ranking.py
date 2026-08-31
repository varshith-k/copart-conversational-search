"""Relevance ranking for filtered inventory.

Scoring is a SQL expression rather than a Python post-sort so that ranking
happens before LIMIT -- otherwise page 2 would be ranked independently of page 1.

Copart withholds bids from the public export, so price cannot contribute.  The
signals used are the ones a salvage buyer actually screens on: does it move, are
there keys, how encumbered is the title, and how new/low-mileage is it.
"""

from __future__ import annotations

from app.domain.filters import SortOrder

RELEVANCE_SCORE_SQL = """(
    CASE run_condition WHEN 'run_and_drive' THEN 40 WHEN 'starts' THEN 20 ELSE 0 END
  + CASE WHEN has_keys = 1 THEN 15 ELSE 0 END
  + CASE title_category
        WHEN 'clean' THEN 20 WHEN 'rebuilt' THEN 10 WHEN 'salvage' THEN 5 ELSE 0 END
  + CASE WHEN year IS NULL THEN 0 ELSE MAX(0, MIN(20, year - 2005)) END
  + CASE WHEN odometer IS NULL OR odometer <= 0
        THEN 0 ELSE MAX(0, 20 - (odometer / 15000.0)) END
)"""

_ORDER_BY: dict[SortOrder, str] = {
    SortOrder.RELEVANCE: f"{RELEVANCE_SCORE_SQL} DESC, year DESC, lot_number",
    SortOrder.YEAR_DESC: "year DESC NULLS LAST, lot_number",
    SortOrder.YEAR_ASC: "year ASC NULLS LAST, lot_number",
    SortOrder.ODOMETER_ASC: "odometer ASC NULLS LAST, lot_number",
    SortOrder.SALE_DATE_ASC: "sale_date ASC NULLS LAST, lot_number",
}


def order_by_clause(sort: SortOrder) -> str:
    return _ORDER_BY[sort]
