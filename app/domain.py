from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from typing import Literal

SYMBOLS = (
    "office",
    "azure",
    "github",
    "linkedin",
    "clipchamp",
    "xbox",
    "copilot",
)

TEEN_SYMBOLS = frozenset({"office", "clipchamp", "xbox"})
YOUNGSTER_SYMBOLS = frozenset({"azure", "github", "linkedin", "copilot"})
ROUND_COUNT = 21
POINTS_PER_MATCH = 5
MILESTONE_INTERVAL = 25
LEVEL_ONE_ROUNDS = 10

AgeGroup = Literal["teenager", "youngster"]


@dataclass(frozen=True, slots=True)
class Lift:
    index: int
    symbol: str
    age_group: AgeGroup
    trio_id: int

    def public_dict(self) -> dict[str, str | int]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Round:
    round_number: int
    level: int
    gift: str
    lifts: tuple[Lift, ...]

    def public_dict(self) -> dict[str, object]:
        return {
            "round_number": self.round_number,
            "level": self.level,
            "gift": self.gift,
            "lifts": [lift.public_dict() for lift in self.lifts],
        }

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "Round":
        lifts = tuple(
            Lift(
                index=int(item["index"]),
                symbol=str(item["symbol"]),
                age_group=item["age_group"],
                trio_id=int(item["trio_id"]),
            )
            for item in value["lifts"]  # type: ignore[index]
        )
        return cls(
            round_number=int(value["round_number"]),
            level=int(value["level"]),
            gift=str(value["gift"]),
            lifts=lifts,
        )


def balanced_deck(rng: random.Random | None = None) -> list[str]:
    deck = list(SYMBOLS) * 3
    (rng or random.SystemRandom()).shuffle(deck)
    return deck


def level_for_round(round_number: int) -> int:
    return 1 if round_number <= LEVEL_ONE_ROUNDS else 2


def lifts_for_level(level: int) -> int:
    if level == 1:
        return 2
    if level == 2:
        return 3
    raise ValueError(f"Unsupported level: {level}")


def _age_group_for(symbol: str) -> AgeGroup:
    if symbol in TEEN_SYMBOLS:
        return "teenager"
    if symbol in YOUNGSTER_SYMBOLS:
        return "youngster"
    raise ValueError(f"Unknown symbol: {symbol}")


def _different_symbol(
    gift: str,
    age_group: AgeGroup,
    rng: random.Random,
) -> str:
    options = TEEN_SYMBOLS if age_group == "teenager" else YOUNGSTER_SYMBOLS
    alternatives = tuple(sorted(options - {gift}))
    return rng.choice(alternatives)


def create_round(
    round_number: int,
    gift: str,
    rng: random.Random | None = None,
) -> Round:
    if gift not in SYMBOLS:
        raise ValueError(f"Unknown gift symbol: {gift}")
    if not 1 <= round_number <= ROUND_COUNT:
        raise ValueError(f"Round must be between 1 and {ROUND_COUNT}.")

    random_source = rng or random.SystemRandom()
    level = level_for_round(round_number)
    lift_count = lifts_for_level(level)
    matching_lift = random_source.randrange(lift_count)
    matching_age = _age_group_for(gift)
    opposite_age: AgeGroup = (
        "youngster" if matching_age == "teenager" else "teenager"
    )
    distractor_ages = [opposite_age]
    if lift_count == 3:
        distractor_ages.append(random_source.choice(("teenager", "youngster")))
    random_source.shuffle(distractor_ages)
    used_trios = list(range(3))
    random_source.shuffle(used_trios)
    lifts: list[Lift] = []
    distractor_index = 0

    for index in range(lift_count):
        if index == matching_lift:
            symbol = gift
        else:
            age_group = distractor_ages[distractor_index]
            distractor_index += 1
            symbol = _different_symbol(gift, age_group, random_source)
        lifts.append(
            Lift(
                index=index,
                symbol=symbol,
                age_group=_age_group_for(symbol),
                trio_id=used_trios[index],
            )
        )

    return Round(
        round_number=round_number,
        level=level,
        gift=gift,
        lifts=tuple(lifts),
    )


def points_for_delivery(current_round: Round, lift_index: int) -> int:
    if lift_index < 0 or lift_index >= len(current_round.lifts):
        raise ValueError("The selected lift is not available.")
    return (
        POINTS_PER_MATCH
        if current_round.lifts[lift_index].symbol == current_round.gift
        else 0
    )
