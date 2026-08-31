"""End-to-end conversational behaviour through the search service."""

from __future__ import annotations

from app.conversation.state import InMemoryConversationStore
from app.domain.enums import TitleCategory
from app.services.search_service import ConversationalSearchService, TurnOutcome


def say(service: ConversationalSearchService, conversation_id: str, message: str) -> TurnOutcome:
    conversation = service.get(conversation_id)
    assert conversation is not None
    return service.handle_message(conversation, message)


def test_the_assignment_walkthrough(service: ConversationalSearchService) -> None:
    """Toyota Camrys under 15k -> 2020+ -> include Accords -> drop price, clean title."""
    conversation_id = service.start().id

    first = say(service, conversation_id, "Show me Toyota Camrys under $15k")
    assert first.filters.makes == ["TOYOTA"]
    assert first.filters.models == ["CAMRY"]
    assert first.filters.max_price_usd == 15_000
    assert {v.lot_number for v in first.vehicles} == {"1001", "1004"}

    second = say(service, conversation_id, "Actually only 2020 or newer")
    assert second.filters.min_year == 2020
    assert second.filters.makes == ["TOYOTA"], "make must survive the refinement"
    assert second.filters.max_price_usd == 15_000, "budget must survive the refinement"

    third = say(service, conversation_id, "Include Accords too")
    assert third.filters.models == ["CAMRY", "ACCORD"]
    assert third.filters.makes == ["TOYOTA", "HONDA"]
    assert third.filters.min_year == 2020, "year must survive widening"
    assert {v.lot_number for v in third.vehicles} == {"2001"}

    fourth = say(service, conversation_id, "Forget the price limit and only clean title")
    assert fourth.filters.max_price_usd is None
    assert fourth.filters.title_categories == [TitleCategory.CLEAN]
    assert fourth.filters.models == ["CAMRY", "ACCORD"], "models must survive removal"


def test_switching_make_releases_a_model_the_new_make_does_not_build(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    say(service, conversation_id, "Toyota Camrys")
    outcome = say(service, conversation_id, "actually Honda")

    assert outcome.filters.makes == ["HONDA"]
    assert outcome.filters.models == []
    assert outcome.total > 0, "a stranded model would have returned nothing"


def test_a_requirement_can_be_replaced_then_removed(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    say(service, conversation_id, "Toyotas under 15k")
    replaced = say(service, conversation_id, "make it under 20k")
    assert replaced.filters.max_price_usd == 20_000

    removed = say(service, conversation_id, "remove the price restriction")
    assert removed.filters.max_price_usd is None
    assert removed.filters.makes == ["TOYOTA"]


def test_mileage_and_year_constraints_accumulate(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    say(service, conversation_id, "Hondas")
    say(service, conversation_id, "less than 40k miles")
    outcome = say(service, conversation_id, "2020 or newer")

    assert outcome.filters.max_odometer == 40_000
    assert outcome.filters.min_year == 2020
    assert outcome.filters.makes == ["HONDA"]
    assert {v.lot_number for v in outcome.vehicles} == {"2002"}


def test_conflicting_price_bounds_are_repaired_across_turns(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    say(service, conversation_id, "under 10k")
    outcome = say(service, conversation_id, "actually at least 20k")

    assert outcome.filters.min_price_usd == 20_000
    assert outcome.filters.max_price_usd is None
    assert outcome.total > 0


def test_a_zero_result_turn_names_the_filter_worth_dropping(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    outcome = say(service, conversation_id, "Toyota Camrys under 1000")

    assert outcome.total == 0
    assert outcome.vehicles == []
    assert ("price", 4) in outcome.relaxations
    assert "Dropping the price filter would give you 4." in outcome.reply


def test_a_combination_no_single_relaxation_fixes_still_answers_cleanly(
    service: ConversationalSearchService,
) -> None:
    """No one filter is to blame here, so none is suggested."""
    conversation_id = service.start().id
    outcome = say(service, conversation_id, "Tesla pickups in Florida under 1000")

    assert outcome.total == 0
    assert outcome.relaxations == []
    assert "No lots match" in outcome.reply


def test_an_unparseable_message_leaves_filters_untouched(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    before = say(service, conversation_id, "Toyota Camrys")
    after = say(service, conversation_id, "what's the weather like")

    assert after.filters == before.filters
    assert "didn't catch any search criteria" in after.reply


def test_reset_clears_state_but_keeps_the_conversation(
    service: ConversationalSearchService,
) -> None:
    conversation_id = service.start().id
    say(service, conversation_id, "Toyota Camrys under 15k")
    outcome = say(service, conversation_id, "start over")

    assert outcome.filters.is_empty
    assert outcome.total == outcome.total and outcome.total > 0
    assert service.get(conversation_id) is not None


def test_removing_a_chip_applies_the_same_merge_path(
    service: ConversationalSearchService,
) -> None:
    conversation = service.start()
    service.handle_message(conversation, "Toyota Camrys under 8000")
    assert conversation.filters.max_price_usd == 8_000

    outcome = service.remove_filter_group(conversation, "price")
    assert outcome.filters.max_price_usd is None
    assert outcome.filters.makes == ["TOYOTA"]


def test_history_records_each_turn(service: ConversationalSearchService) -> None:
    conversation = service.start()
    service.handle_message(conversation, "Toyota Camrys")
    service.handle_message(conversation, "2020 or newer")

    assert [turn.user_message for turn in conversation.turns] == [
        "Toyota Camrys",
        "2020 or newer",
    ]
    assert conversation.turns[-1].filters.min_year == 2020


def test_two_conversations_do_not_share_filters(
    service: ConversationalSearchService,
) -> None:
    first = service.start()
    second = service.start()
    service.handle_message(first, "Toyota Camrys under 15k")
    service.handle_message(second, "Ford pickups")

    assert first.filters.makes == ["TOYOTA"]
    assert second.filters.makes == ["FORD"]


def test_paging_does_not_add_a_turn(service: ConversationalSearchService) -> None:
    conversation = service.start()
    service.handle_message(conversation, "show me everything with keys")
    turns_before = len(conversation.turns)

    page = service.page(conversation, limit=2, offset=2)
    assert page.offset == 2
    assert len(conversation.turns) == turns_before


def test_an_expired_conversation_is_reported_as_missing() -> None:
    store = InMemoryConversationStore(max_conversations=1)
    first = store.create()
    store.create()
    assert store.get(first.id) is None


def test_the_conversation_store_is_bounded() -> None:
    """Unbounded session storage keyed by a client id is a memory leak."""
    store = InMemoryConversationStore(max_conversations=3)
    ids = [store.create().id for _ in range(5)]

    assert len(store) == 3
    assert store.get(ids[0]) is None
    assert store.get(ids[-1]) is not None
