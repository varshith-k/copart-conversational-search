"""Deterministic filter extraction.

This is the default extractor: it needs no API key, no network and no model, so
the project runs and its behaviour is reproducible for anyone who clones it.

Message text is scanned in a fixed order and each match blanks out the span it
consumed, so later passes cannot re-read the same words.  Order matters for real
phrases: "clear title" is a title value, but "clear" is also a removal verb and
"title" a removal target, so categorical values are claimed before removals.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.domain.filters import FilterUpdate, SearchFilters
from app.domain.text import search_key
from app.nlu import lexicon as lex
from app.nlu.base import ExtractionResult
from app.nlu.numbers import extract_numeric_constraints
from app.search.repository import Vocabulary

MAX_MAKE_MODEL_NGRAM = 3
MIN_NAME_KEY_LENGTH = 3

# Words that must never be read as a make or model, because they carry meaning
# elsewhere in the grammar.
STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "the", "any", "all", "also", "too", "more", "less", "than", "under",
    "over", "between", "from", "with", "without", "show", "me", "find", "want", "need", "only",
    "just", "some", "other", "another", "that", "this", "these", "those", "car", "cars",
    "vehicle", "vehicles", "lot", "lots", "auction", "inventory", "search", "results", "price",
    "priced", "bid", "bids", "budget", "cost", "costs", "cheap", "expensive", "dollars", "usd",
    "year", "years", "old", "older", "new", "newer", "newest", "mile", "miles", "mileage",
    "odometer", "make", "makes", "model", "models", "title", "titles", "damage", "damaged",
    "condition", "location", "state", "remove", "forget", "drop", "clear", "ignore", "keep",
    "add", "include", "instead", "actually", "change", "switch", "is", "are", "was", "were",
    "be", "been", "have", "has", "had", "do", "does", "did", "can", "could", "would", "should",
    "good", "great", "best", "top", "nice", "clean", "dirty", "run", "runs", "running", "drive",
    "drives", "driving",
})

_LOCATION_PREPOSITION = re.compile(
    r"\b(?:in|near|around|from|at|located in|within)\s+([a-z]{2})\b"
)

_CONDITION_PHRASES: tuple[tuple[re.Pattern[str], str, bool], ...] = (
    (
        re.compile(r"\b(?:doesn'?t run|does not run|not running|non[- ]runner)\b"),
        "run_and_drive",
        False,
    ),
    (re.compile(r"\bruns?\s*(?:and|&)\s*drives?\b"), "run_and_drive", True),
    (re.compile(r"\brun\s*(?:and|&)\s*drive\b"), "run_and_drive", True),
    (re.compile(r"\bdriv(?:e)?able\b"), "run_and_drive", True),
    (re.compile(r"\b(?:no|without|missing)\s+keys?\b"), "has_keys", False),
    (re.compile(r"\b(?:with|has|have|including)\s+keys?\b"), "has_keys", True),
    (re.compile(r"\bkeys?\s+included\b"), "has_keys", True),
)

_ARTICLE = r"(?:the|my|a|an|this)\s+"


@dataclass
class _Scan:
    """Message text plus the update being assembled from it."""

    text: str
    set_values: dict[str, Any]
    add_values: dict[str, list[Any]]
    remove_fields: list[str]
    understood: list[str]

    def consume(self, start: int, end: int) -> None:
        self.text = self.text[:start] + " " * (end - start) + self.text[end:]

    def note(self, description: str) -> None:
        if description not in self.understood:
            self.understood.append(description)


def _normalize(message: str) -> str:
    return re.sub(r"\s+", " ", message.lower()).strip()


class RuleBasedFilterExtractor:
    """Pattern-based `FilterExtractor`."""

    name = "rules"

    def extract(
        self, message: str, *, current: SearchFilters, vocabulary: Vocabulary
    ) -> ExtractionResult:
        text = _normalize(message)
        if not text:
            return ExtractionResult(FilterUpdate(), source=self.name)

        if any(phrase in text for phrase in lex.RESET_PHRASES):
            return ExtractionResult(
                FilterUpdate(reset=True), understood=("start a new search",), source=self.name
            )

        adding = self._is_addition(text)
        scan = _Scan(text=text, set_values={}, add_values={}, remove_fields=[], understood=[])

        self._scan_conditions(scan)
        self._scan_categoricals(scan, adding)
        self._scan_locations(scan, vocabulary, adding)
        self._scan_removals(scan)
        self._scan_numbers(scan)
        self._scan_makes_and_models(scan, vocabulary, adding)

        update = FilterUpdate(
            set_values=scan.set_values,
            add_values=scan.add_values,
            remove_fields=scan.remove_fields,
        )
        return ExtractionResult(
            update=update, understood=tuple(scan.understood), source=self.name
        )

    # -- passes ---------------------------------------------------------------

    @staticmethod
    def _is_addition(text: str) -> bool:
        """Whether this turn widens an existing requirement rather than replacing it."""
        if any(cue in text for cue in lex.REPLACEMENT_CUES):
            return False
        return any(cue in text for cue in lex.ADDITION_CUES)

    def _scan_conditions(self, scan: _Scan) -> None:
        for pattern, field_name, value in _CONDITION_PHRASES:
            match = pattern.search(scan.text)
            if match and field_name not in scan.set_values:
                scan.set_values[field_name] = value
                scan.note(f"{field_name.replace('_', ' ')}: {'yes' if value else 'no'}")
                scan.consume(*match.span())

    def _scan_categoricals(self, scan: _Scan, adding: bool) -> None:
        self._scan_phrase_map(scan, lex.TITLE_PHRASES, "title_categories", "title", adding)
        self._scan_phrase_map(
            scan, lex.VEHICLE_TYPE_PHRASES, "vehicle_types", "type", adding
        )
        self._scan_phrase_map(
            scan, lex.TRANSMISSION_PHRASES, "transmissions", "transmission", adding
        )
        self._scan_phrase_map(scan, lex.FUEL_PHRASES, "fuel_types", "fuel", adding)
        self._scan_phrase_map(
            scan, lex.DRIVETRAIN_PHRASES, "drivetrains", "drivetrain", adding
        )
        self._scan_damage(scan, adding)

    def _scan_phrase_map(
        self,
        scan: _Scan,
        phrases: Mapping[str, StrEnum],
        field_name: str,
        label: str,
        adding: bool,
    ) -> None:
        matched: list[Any] = []
        for phrase in sorted(phrases, key=len, reverse=True):
            for match in list(re.finditer(rf"\b{re.escape(phrase)}\b", scan.text)):
                value = phrases[phrase]
                if value not in matched:
                    matched.append(value)
                    scan.note(f"{label}: {value}")
                scan.consume(*match.span())
        if matched:
            self._assign(scan, field_name, matched, adding)

    def _scan_damage(self, scan: _Scan, adding: bool) -> None:
        matched: list[str] = []
        for phrase in sorted(lex.DAMAGE_PHRASES, key=len, reverse=True):
            for match in list(re.finditer(rf"\b{re.escape(phrase)}\b", scan.text)):
                for value in lex.DAMAGE_PHRASES[phrase]:
                    if value not in matched:
                        matched.append(value)
                scan.note(f"damage: {phrase}")
                scan.consume(*match.span())
        if matched:
            self._assign(scan, "damage_types", matched, adding)

    def _scan_locations(self, scan: _Scan, vocabulary: Vocabulary, adding: bool) -> None:
        matched: list[str] = []
        for name in sorted(lex.LOCATION_NAMES, key=len, reverse=True):
            for match in list(re.finditer(rf"\b{re.escape(name)}\b", scan.text)):
                code = lex.LOCATION_NAMES[name]
                if code not in matched:
                    matched.append(code)
                    scan.note(f"location: {name.title()}")
                scan.consume(*match.span())

        # Bare two-letter codes only count after a locating preposition, since
        # "in", "or" and "me" are all state codes and all common words.
        for match in list(_LOCATION_PREPOSITION.finditer(scan.text)):
            code = match.group(1).upper()
            if code in lex.LOCATION_CODES and (not vocabulary.states or code in vocabulary.states):
                if code not in matched:
                    matched.append(code)
                    scan.note(f"location: {code}")
                scan.consume(*match.span())

        if matched:
            self._assign(scan, "locations", matched, adding)

    def _scan_removals(self, scan: _Scan) -> None:
        cues = "|".join(re.escape(cue) for cue in lex.REMOVAL_CUES)
        for noun in sorted(lex.FILTER_NOUNS, key=len, reverse=True):
            pattern = re.compile(rf"\b(?:{cues})\s+(?:{_ARTICLE})?{re.escape(noun)}\b")
            match = pattern.search(scan.text)
            if not match:
                continue
            group = lex.FILTER_NOUNS[noun]
            if group not in scan.remove_fields:
                scan.remove_fields.append(group)
                scan.note(f"remove {group.replace('_', ' ')}")
            scan.consume(*match.span())

    def _scan_numbers(self, scan: _Scan) -> None:
        for constraint in extract_numeric_constraints(scan.text):
            scan.set_values[constraint.field_name] = constraint.value
            scan.note(f"{constraint.field_name.replace('_', ' ')}: {constraint.value:g}")

    def _scan_makes_and_models(
        self, scan: _Scan, vocabulary: Vocabulary, adding: bool
    ) -> None:
        make_index = _name_index(vocabulary.makes)
        for alias, canonical in lex.MAKE_ALIASES.items():
            if canonical in vocabulary.makes or not vocabulary.makes:
                make_index.setdefault(search_key(alias), canonical)
        model_index = _name_index(vocabulary.models)

        makes = self._match_names(scan, make_index)
        models = self._match_names(scan, model_index)

        # A model implies its make: "include Accords too" has to widen the make
        # filter as well, or an active `make = TOYOTA` silently excludes it.
        if models and vocabulary.models_by_make:
            for model in models:
                owners = [
                    make
                    for make, owned in vocabulary.models_by_make.items()
                    if model in owned
                ]
                if len(owners) == 1 and owners[0] not in makes:
                    makes.append(owners[0])

        if makes:
            self._assign(scan, "makes", makes, adding)
            scan.note(f"make: {', '.join(makes)}")
        if models:
            self._assign(scan, "models", models, adding)
            scan.note(f"model: {', '.join(models)}")

    def _match_names(self, scan: _Scan, index: dict[str, str]) -> list[str]:
        tokens = list(re.finditer(r"[a-z0-9][a-z0-9\-]*", scan.text))
        matched: list[str] = []
        position = 0
        while position < len(tokens):
            for size in range(min(MAX_MAKE_MODEL_NGRAM, len(tokens) - position), 0, -1):
                span = tokens[position : position + size]
                phrase = " ".join(token.group(0) for token in span)
                if size == 1 and phrase in STOPWORDS:
                    continue
                canonical = _lookup(index, phrase)
                if canonical is None:
                    continue
                if canonical not in matched:
                    matched.append(canonical)
                scan.consume(span[0].start(), span[-1].end())
                position += size
                break
            else:
                position += 1
        return matched

    @staticmethod
    def _assign(scan: _Scan, field_name: str, values: list[Any], adding: bool) -> None:
        target = scan.add_values if adding else scan.set_values
        if adding:
            target.setdefault(field_name, []).extend(
                value for value in values if value not in target[field_name]
            )
        else:
            existing = target.setdefault(field_name, [])
            existing.extend(value for value in values if value not in existing)


def _name_index(names: frozenset[str]) -> dict[str, str]:
    """Map folded keys to their canonical inventory spelling."""
    index: dict[str, str] = {}
    for name in names:
        key = search_key(name)
        if len(key) >= MIN_NAME_KEY_LENGTH:
            index.setdefault(key, name)
    return index


def _lookup(index: dict[str, str], phrase: str) -> str | None:
    key = search_key(phrase)
    if len(key) < MIN_NAME_KEY_LENGTH:
        return None
    if key in index:
        return index[key]
    # "Camrys", "Accords" -- plural of a model name.
    if key.endswith("S") and key[:-1] in index:
        return index[key[:-1]]
    return None
