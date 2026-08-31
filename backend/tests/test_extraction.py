"""Rule-based extraction of filters from a single message."""

from __future__ import annotations

import pytest

from app.domain.enums import FuelType, TitleCategory, Transmission, VehicleType
from app.domain.filters import SearchFilters
from app.nlu.rules import RuleBasedFilterExtractor
from app.search.repository import Vocabulary

VOCABULARY = Vocabulary(
    makes=frozenset({"TOYOTA", "HONDA", "FORD", "TESLA", "MERCEDES-BENZ", "NISSAN"}),
    models=frozenset({"CAMRY", "ACCORD", "CIVIC", "CRV", "F150", "MODEL 3", "ALTIMA"}),
    models_by_make={
        "TOYOTA": frozenset({"CAMRY"}),
        "HONDA": frozenset({"ACCORD", "CIVIC", "CRV"}),
        "FORD": frozenset({"F150"}),
        "TESLA": frozenset({"MODEL 3"}),
        "NISSAN": frozenset({"ALTIMA"}),
    },
    damage_types=frozenset({"FRONT END", "HAIL", "WATER/FLOOD"}),
    states=frozenset({"FL", "TX", "CA", "GA"}),
)


@pytest.fixture
def extractor() -> RuleBasedFilterExtractor:
    return RuleBasedFilterExtractor()


def parse(extractor: RuleBasedFilterExtractor, message: str, **current: object) -> object:
    return extractor.extract(
        message, current=SearchFilters(**current), vocabulary=VOCABULARY
    ).update


def test_initial_query_extracts_make_model_and_budget(
    extractor: RuleBasedFilterExtractor,
) -> None:
    update = parse(extractor, "Show me Toyota Camrys under $15k")
    assert update.set_values["makes"] == ["TOYOTA"]
    assert update.set_values["models"] == ["CAMRY"]
    assert update.set_values["max_price_usd"] == 15_000


def test_plural_and_punctuated_model_names(extractor: RuleBasedFilterExtractor) -> None:
    assert parse(extractor, "show me accords").set_values["models"] == ["ACCORD"]
    assert parse(extractor, "any CR-V listings").set_values["models"] == ["CRV"]


def test_make_nickname_resolves_to_inventory_spelling(
    extractor: RuleBasedFilterExtractor,
) -> None:
    assert parse(extractor, "mercedes coupes").set_values["makes"] == ["MERCEDES-BENZ"]


def test_addition_cue_widens_instead_of_replacing(
    extractor: RuleBasedFilterExtractor,
) -> None:
    update = parse(extractor, "Include Accords too", makes=["TOYOTA"], models=["CAMRY"])
    assert update.add_values["models"] == ["ACCORD"]
    assert not update.set_values


def test_naming_a_model_also_widens_its_make(extractor: RuleBasedFilterExtractor) -> None:
    """Adding ACCORD under an active make=TOYOTA would otherwise match nothing."""
    update = parse(extractor, "Include Accords too", makes=["TOYOTA"])
    assert update.add_values["makes"] == ["HONDA"]


def test_replacement_cue_overwrites(extractor: RuleBasedFilterExtractor) -> None:
    update = parse(extractor, "actually make that Honda", makes=["TOYOTA"])
    assert update.set_values["makes"] == ["HONDA"]
    assert not update.add_values


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("under 20k", {"max_price_usd": 20_000}),
        ("between 15k and 25k", {"min_price_usd": 15_000, "max_price_usd": 25_000}),
        ("cheaper than $8,500", {"max_price_usd": 8_500}),
        ("at least 5000", {"min_price_usd": 5_000}),
        ("newer than 2021", {"min_year": 2021}),
        ("2020 or newer", {"min_year": 2020}),
        ("older than 2015", {"max_year": 2015}),
        ("between 2015 and 2018", {"min_year": 2015, "max_year": 2018}),
        ("less than 50k miles", {"max_odometer": 50_000}),
        ("under 100,000 miles", {"max_odometer": 100_000}),
        ("repair cost under 3000", {"max_repair_cost_usd": 3_000}),
    ],
)
def test_numeric_phrasings(
    extractor: RuleBasedFilterExtractor, message: str, expected: dict[str, float]
) -> None:
    assert parse(extractor, message).set_values == pytest.approx(expected)


def test_a_bare_year_pins_both_bounds(extractor: RuleBasedFilterExtractor) -> None:
    update = parse(extractor, "2020 Camry")
    assert update.set_values["min_year"] == update.set_values["max_year"] == 2020


@pytest.mark.parametrize(
    ("message", "field_name", "expected"),
    [
        ("only automatic", "transmissions", [Transmission.AUTOMATIC]),
        ("manual transmission please", "transmissions", [Transmission.MANUAL]),
        ("clean title only", "title_categories", [TitleCategory.CLEAN]),
        ("salvage title", "title_categories", [TitleCategory.SALVAGE]),
        ("electric only", "fuel_types", [FuelType.ELECTRIC]),
        ("show me SUVs", "vehicle_types", [VehicleType.SUV]),
        ("hail damage", "damage_types", ["HAIL"]),
        ("flood damage", "damage_types", ["WATER/FLOOD"]),
        ("in Florida", "locations", ["FL"]),
        ("cars in TX", "locations", ["TX"]),
    ],
)
def test_categorical_phrasings(
    extractor: RuleBasedFilterExtractor,
    message: str,
    field_name: str,
    expected: list[object],
) -> None:
    assert parse(extractor, message).set_values[field_name] == expected


def test_clear_title_is_a_value_not_a_removal(extractor: RuleBasedFilterExtractor) -> None:
    """"clear" is also a removal verb; the title value has to win."""
    update = parse(extractor, "clear title only")
    assert update.set_values["title_categories"] == [TitleCategory.CLEAN]
    assert update.remove_fields == []


def test_condition_phrases(extractor: RuleBasedFilterExtractor) -> None:
    assert parse(extractor, "runs and drives").set_values["run_and_drive"] is True
    assert parse(extractor, "no keys").set_values["has_keys"] is False
    assert parse(extractor, "with keys").set_values["has_keys"] is True


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("remove the mileage limit", ["mileage"]),
        ("forget the price limit", ["price"]),
        ("I don't care about price anymore", ["price"]),
        ("drop the year restriction", ["year"]),
        ("any make", ["make"]),
        ("ignore the location", ["location"]),
    ],
)
def test_removal_phrasings(
    extractor: RuleBasedFilterExtractor, message: str, expected: list[str]
) -> None:
    assert parse(extractor, message).remove_fields == expected


@pytest.mark.parametrize("message", ["start over", "reset", "clear everything"])
def test_reset_phrasings(extractor: RuleBasedFilterExtractor, message: str) -> None:
    assert parse(extractor, message).reset is True


def test_one_turn_can_remove_and_set_together(extractor: RuleBasedFilterExtractor) -> None:
    update = parse(extractor, "Forget the price limit and only clean title")
    assert update.remove_fields == ["price"]
    assert update.set_values["title_categories"] == [TitleCategory.CLEAN]


@pytest.mark.parametrize(
    "message",
    ["", "   ", "hello there", "!!!", "asdkjhaskdjh", "why is the sky blue"],
)
def test_unparseable_input_yields_no_change_rather_than_an_error(
    extractor: RuleBasedFilterExtractor, message: str
) -> None:
    assert parse(extractor, message).is_noop


def test_extraction_never_reads_a_stopword_as_a_model(
    extractor: RuleBasedFilterExtractor,
) -> None:
    update = parse(extractor, "show me the best cars under 10k")
    assert "models" not in update.set_values
    assert "makes" not in update.set_values


def test_a_folded_copart_make_variant_is_searchable_by_nickname(
    extractor: RuleBasedFilterExtractor,
) -> None:
    """Ingestion folds Copart's CHEVY/CHEV spellings, so only CHEVROLET is in scope."""
    vocabulary = Vocabulary(makes=frozenset({"CHEVROLET"}), models=frozenset())
    update = extractor.extract(
        "chevy pickups", current=SearchFilters(), vocabulary=vocabulary
    ).update
    assert update.set_values["makes"] == ["CHEVROLET"]
