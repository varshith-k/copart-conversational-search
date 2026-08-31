"""Text keys shared by ingestion, search and natural-language matching."""

from __future__ import annotations

import re

_NON_ALNUM = re.compile(r"[^A-Z0-9]")


def search_key(value: str) -> str:
    """Fold a make/model into a comparison key.

    Copart writes the Honda CR-V as "CRV" while users type "CR-V" or "cr v";
    all three collapse to `CRV`.  Ingestion stores this key in an indexed
    column so the fold costs nothing at query time.
    """
    return _NON_ALNUM.sub("", value.upper())
