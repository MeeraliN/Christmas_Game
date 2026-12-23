from __future__ import annotations

import random
from collections import Counter

import pytest

from app.domain import (
    POINTS_PER_MATCH,
    ROUND_COUNT,
    SYMBOLS,
    TEEN_SYMBOLS,
    YOUNGSTER_SYMBOLS,
    balanced_deck,
    create_round,
    points_for_delivery,
)


def test_balanced_deck_contains_every_symbol_exactly_three_times() -> None:
    deck = balanced_deck(random.Random(7))

    assert len(deck) == ROUND_COUNT
    assert Counter(deck) == Counter({symbol: 3 for symbol in SYMBOLS})


def test_balanced_decks_are_not_a_fixed_sequence() -> None:
    first = balanced_deck(random.Random(1))
    second = balanced_deck(random.Random(2))

    assert first != second


@pytest.mark.parametrize("round_number", range(1, ROUND_COUNT + 1))
def test_every_round_has_valid_passengers_and_guaranteed_match(
    round_number: int,
) -> None:
    for seed in range(8):
        gift = SYMBOLS[(round_number + seed) % len(SYMBOLS)]
        current = create_round(round_number, gift, random.Random(seed))

        assert current.round_number == round_number
        assert current.level == (1 if round_number <= 10 else 2)
        assert len(current.lifts) == (2 if round_number <= 10 else 3)
        assert len([lift for lift in current.lifts if lift.symbol == gift]) >= 1
        assert len({lift.trio_id for lift in current.lifts}) == len(current.lifts)
        for lift in current.lifts:
            if lift.age_group == "teenager":
                assert lift.symbol in TEEN_SYMBOLS
            else:
                assert lift.symbol in YOUNGSTER_SYMBOLS


def test_distractor_lifts_do_not_accidentally_match_the_gift() -> None:
    for round_number in (1, 10, 11, 21):
        current = create_round(round_number, "office", random.Random(11))
        matches = [lift for lift in current.lifts if lift.symbol == "office"]
        nonmatches = [lift for lift in current.lifts if lift.symbol != "office"]
        assert len(matches) == 1
        assert nonmatches


def test_rounds_always_include_both_age_groups() -> None:
    for round_number in (1, 10, 11, 21):
        for seed in range(10):
            current = create_round(
                round_number,
                SYMBOLS[seed % len(SYMBOLS)],
                random.Random(seed),
            )
            assert {lift.age_group for lift in current.lifts} == {
                "teenager",
                "youngster",
            }


def test_delivery_scores_only_the_matching_lift() -> None:
    current = create_round(1, "copilot", random.Random(2))
    match_index = next(
        lift.index for lift in current.lifts if lift.symbol == current.gift
    )
    wrong_index = next(
        lift.index for lift in current.lifts if lift.symbol != current.gift
    )

    assert points_for_delivery(current, match_index) == POINTS_PER_MATCH
    assert points_for_delivery(current, wrong_index) == 0
    with pytest.raises(ValueError):
        points_for_delivery(current, 2)
