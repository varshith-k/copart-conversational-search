"""Numeric constraints: price, mileage, repair cost and model year.

The hard part is not the arithmetic, it is deciding which dimension a bare
number belongs to.  "under 20k" is a budget, "under 50k miles" is an odometer
reading and "newer than 2021" is a model year, and all three are the same
grammar with different neighbours.  Ranges are matched before single-sided
comparisons so "between 15k and 25k" is never read as two independent bounds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MIN_PLAUSIBLE_YEAR = 1950
MAX_PLAUSIBLE_YEAR = date.today().year + 2

# "low mileage" has no objective definition; this is the project's stated
# interpretation rather than a value read from the data.
LOW_MILEAGE_CEILING = 75_000

_AMOUNT = r"\$?\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k|m)?\b"

_MAX_CUES = (
    "under", "below", "less than", "lower than", "cheaper than", "no more than",
    "at most", "up to", "max", "maximum", "within", "not more than",
)
_MIN_CUES = (
    "over", "above", "more than", "at least", "greater than", "minimum", "min",
    "starting at", "north of", "no less than",
)

_MILEAGE_UNITS = re.compile(r"^\s*(?:miles|mile|mi|k\s*miles|kms?|kilometers?)\b")
_PRICE_CUES = re.compile(
    r"\b(price|priced|bid|bids|budget|cost|costs|spend|pay|paying|dollars?|usd|cheap|expensive)\b"
)
_REPAIR_CUES = re.compile(r"\brepair\b")


@dataclass(frozen=True)
class NumericConstraint:
    field_name: str
    value: float
    phrase: str


def _to_number(digits: str, suffix: str | None) -> float:
    value = float(digits.replace(",", ""))
    if suffix == "k":
        value *= 1_000
    elif suffix == "m":
        value *= 1_000_000
    return value


def _looks_like_year(digits: str, suffix: str | None, value: float) -> bool:
    """A bare four-digit integer inside the plausible model-year window."""
    return (
        suffix is None
        and "," not in digits
        and "." not in digits
        and len(digits) == 4
        and MIN_PLAUSIBLE_YEAR <= value <= MAX_PLAUSIBLE_YEAR
    )


def _dimension(
    text: str, match_end: int, digits: str, suffix: str | None, value: float, saw_dollar: bool
) -> str:
    """Decide which quantity a number refers to from its immediate context."""
    trailing = text[match_end : match_end + 16]
    if _MILEAGE_UNITS.match(trailing):
        return "odometer"
    if saw_dollar:
        return "price"
    if _REPAIR_CUES.search(text):
        return "repair_cost_usd"
    if _looks_like_year(digits, suffix, value):
        return "year"
    if _PRICE_CUES.search(text):
        return "price"
    return "price"


_FIELD_NAMES: dict[tuple[str, str], str] = {
    ("price", "min"): "min_price_usd",
    ("price", "max"): "max_price_usd",
    ("odometer", "min"): "min_odometer",
    ("odometer", "max"): "max_odometer",
    ("repair_cost_usd", "min"): "min_repair_cost_usd",
    ("repair_cost_usd", "max"): "max_repair_cost_usd",
    ("year", "min"): "min_year",
    ("year", "max"): "max_year",
}


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


class _Scanner:
    """Consumes matched spans so later patterns cannot re-read the same number."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.constraints: list[NumericConstraint] = []

    def add(self, field_name: str, value: float, phrase: str) -> None:
        self.constraints.append(NumericConstraint(field_name, value, phrase))

    def consume(self, start: int, end: int) -> None:
        self.text = _blank(self.text, start, end)


_RANGE_PATTERNS = (
    re.compile(rf"\b(?:between|from)\s+{_AMOUNT}\s+(?:and|to|-|through)\s+{_AMOUNT}"),
    # Shoppers paste en/em dashes as often as hyphens.
    re.compile(rf"{_AMOUNT}\s*(?:-|\u2013|\u2014|to)\s*{_AMOUNT}"),
)

_YEAR_MIN_PATTERNS = (
    re.compile(r"\b(?:newer than|later than|after|since|from)\s+(\d{4})\b"),
    re.compile(r"\b(\d{4})\s*(?:or\s+(?:newer|later|above|up)|and\s+(?:newer|later|up)|\+)"),
)
_YEAR_MAX_PATTERNS = (
    re.compile(r"\b(?:older than|earlier than|before|prior to)\s+(\d{4})\b"),
    re.compile(r"\b(\d{4})\s*(?:or\s+(?:older|earlier|below)|and\s+(?:older|earlier))\b"),
)

_EXACT_YEAR = re.compile(r"\b(\d{4})\b")

_LOW_MILEAGE = re.compile(r"\blow\s+(?:mileage|miles)\b")


def extract_numeric_constraints(text: str) -> list[NumericConstraint]:
    """Find every numeric constraint in a message.

    Model-year phrasings ("newer than 2021") are treated as inclusive, matching
    how shoppers use them: "2021 or newer" and "newer than 2021" both mean 2021
    is acceptable.
    """
    scanner = _Scanner(text)

    _scan_year_bounds(scanner)
    _scan_ranges(scanner)
    _scan_comparisons(scanner)
    _scan_exact_year(scanner)

    if _LOW_MILEAGE.search(text):
        scanner.add("max_odometer", LOW_MILEAGE_CEILING, "low mileage")

    return scanner.constraints


def _scan_year_bounds(scanner: _Scanner) -> None:
    for patterns, bound in ((_YEAR_MIN_PATTERNS, "min"), (_YEAR_MAX_PATTERNS, "max")):
        for pattern in patterns:
            for match in list(pattern.finditer(scanner.text)):
                year = int(match.group(1))
                if not (MIN_PLAUSIBLE_YEAR <= year <= MAX_PLAUSIBLE_YEAR):
                    continue
                scanner.add(_FIELD_NAMES[("year", bound)], year, match.group(0).strip())
                scanner.consume(*match.span())


def _scan_ranges(scanner: _Scanner) -> None:
    for pattern in _RANGE_PATTERNS:
        for match in list(pattern.finditer(scanner.text)):
            low_digits, low_suffix, high_digits, high_suffix = match.groups()
            low = _to_number(low_digits, low_suffix)
            high = _to_number(high_digits, high_suffix)
            saw_dollar = "$" in match.group(0)
            dimension = _dimension(
                scanner.text, match.end(), high_digits, high_suffix, high, saw_dollar
            )
            if dimension == "year" and not _looks_like_year(low_digits, low_suffix, low):
                dimension = "price"
            low, high = min(low, high), max(low, high)
            phrase = match.group(0).strip()
            scanner.add(_FIELD_NAMES[(dimension, "min")], low, phrase)
            scanner.add(_FIELD_NAMES[(dimension, "max")], high, phrase)
            scanner.consume(*match.span())


def _comparison_patterns() -> tuple[tuple[re.Pattern[str], str], ...]:
    patterns: list[tuple[re.Pattern[str], str]] = []
    for cues, bound in ((_MAX_CUES, "max"), (_MIN_CUES, "min")):
        joined = "|".join(re.escape(cue) for cue in cues)
        patterns.append((re.compile(rf"\b(?:{joined})\s+{_AMOUNT}"), bound))
    # Trailing forms: "20k or less", "50,000 miles or more".
    patterns.append((re.compile(rf"{_AMOUNT}\s*(?:miles?\s*)?or\s+(?:less|under|below)"), "max"))
    patterns.append((re.compile(rf"{_AMOUNT}\s*(?:miles?\s*)?or\s+(?:more|above|over)"), "min"))
    return tuple(patterns)


_COMPARISONS = _comparison_patterns()


def _scan_comparisons(scanner: _Scanner) -> None:
    for pattern, bound in _COMPARISONS:
        for match in list(pattern.finditer(scanner.text)):
            digits, suffix = match.group(1), match.group(2)
            value = _to_number(digits, suffix)
            dimension = _dimension(
                scanner.text, match.end(), digits, suffix, value, "$" in match.group(0)
            )
            scanner.add(_FIELD_NAMES[(dimension, bound)], value, match.group(0).strip())
            scanner.consume(*match.span())


def _scan_exact_year(scanner: _Scanner) -> None:
    """A bare year ("2020 Camry") pins both bounds to that year."""
    for match in list(_EXACT_YEAR.finditer(scanner.text)):
        year = int(match.group(1))
        if not (MIN_PLAUSIBLE_YEAR <= year <= MAX_PLAUSIBLE_YEAR):
            continue
        scanner.add("min_year", year, match.group(0))
        scanner.add("max_year", year, match.group(0))
        scanner.consume(*match.span())
