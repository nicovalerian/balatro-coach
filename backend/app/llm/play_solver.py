"""
Works out the best play for a hand read from a screenshot, and its exact score.

Models pick sensible cards but get long sums wrong, so the sum is done here: every play of one to
five cards, with enhancements, editions, seals, and each joker whose effect is fixed. A joker whose
value isn't on screen (one that grows, one that depends on sell values, one that rolls dice) is
left out and named, so the coach can say what the score doesn't include.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations, permutations

from .hand_eval import (
    RANK_TO_CHIPS,
    RANK_TO_STRAIGHT_VALUE,
    ParsedCard,
    _classify_hand,
    _format_card,
    _scoring_cards,
    compute_hand_stats,
)

FACES = {"J", "Q", "K"}
MAX_HAND = 12

# Each time a card scores: (test, chips, mult, x mult)
ON_SCORED = {
    "Greedy Joker": (lambda c: c.has_suit("Diamonds"), 0, 3, 1),
    "Lusty Joker": (lambda c: c.has_suit("Hearts"), 0, 3, 1),
    "Wrathful Joker": (lambda c: c.has_suit("Spades"), 0, 3, 1),
    "Gluttonous Joker": (lambda c: c.has_suit("Clubs"), 0, 3, 1),
    "Arrowhead": (lambda c: c.has_suit("Spades"), 50, 0, 1),
    "Onyx Agate": (lambda c: c.has_suit("Clubs"), 0, 7, 1),
    "Scary Face": (lambda c: c.rank in FACES, 30, 0, 1),
    "Smiley Face": (lambda c: c.rank in FACES, 0, 5, 1),
    "Even Steven": (lambda c: c.rank in {"2", "4", "6", "8", "10"}, 0, 4, 1),
    "Odd Todd": (lambda c: c.rank in {"A", "3", "5", "7", "9"}, 31, 0, 1),
    "Scholar": (lambda c: c.rank == "A", 20, 4, 1),
    "Walkie Talkie": (lambda c: c.rank in {"10", "4"}, 10, 4, 1),
    "Fibonacci": (lambda c: c.rank in {"A", "2", "3", "5", "8"}, 0, 8, 1),
    "Triboulet": (lambda c: c.rank in {"K", "Q"}, 0, 0, 2),
}

# Once per hand: what the hand must contain, then chips, mult, x mult
ON_HAND = {
    "Joker": ("any", 0, 4, 1),
    "Gros Michel": ("any", 0, 15, 1),
    "Cavendish": ("any", 0, 0, 3),
    "Stuntman": ("any", 250, 0, 1),
    "Jolly Joker": ("pair", 0, 8, 1),
    "Zany Joker": ("three", 0, 12, 1),
    "Mad Joker": ("two pair", 0, 10, 1),
    "Crazy Joker": ("straight", 0, 12, 1),
    "Droll Joker": ("flush", 0, 10, 1),
    "Sly Joker": ("pair", 50, 0, 1),
    "Wily Joker": ("three", 100, 0, 1),
    "Clever Joker": ("two pair", 80, 0, 1),
    "Devious Joker": ("straight", 100, 0, 1),
    "Crafty Joker": ("flush", 80, 0, 1),
    "The Duo": ("pair", 0, 0, 2),
    "The Trio": ("three", 0, 0, 3),
    "The Family": ("four", 0, 0, 4),
    "The Order": ("straight", 0, 0, 3),
    "The Tribe": ("flush", 0, 0, 2),
}

# Handled in the code below.
SPECIAL = {
    "Half Joker", "Abstract Joker", "Banner", "Mystic Summit", "Acrobat", "Blackboard", "Bull", "Bootstraps",
    "Photograph", "Hanging Chad", "Hack", "Sock and Buskin", "Seltzer", "Dusk", "Splash",
    "Baron", "Shoot the Moon", "Raised Fist", "Mime", "Blueprint", "Brainstorm",
}

# These never change a hand's score, so leaving them out needs no mention.
NO_SCORE = {
    "Credit Card", "Chaos the Clown", "Delayed Gratification", "Golden Joker", "Egg", "Burglar", "Juggler",
    "Drunkard", "Certificate", "Trading Card", "Mail-In Rebate", "To the Moon", "Hallucination", "Cartomancer",
    "Astronomer", "Riff-Raff", "Reserved Parking", "Business Card", "Faceless Joker", "To Do List", "Golden Ticket",
    "Rough Gem", "Rocket", "Cloud 9", "Satellite", "Gift Card", "Turtle Bean", "Troubadour", "Merry Andy", "Mr. Bones",
    "Luchador", "Diet Cola", "Perkeo", "Chicot", "Burnt Joker", "Marble Joker", "DNA", "Sixth Sense", "Superposition",
    "Séance", "Vagabond", "Midas Mask", "Invisible Joker", "Showman", "Space Joker", "8 Ball", "Matador",
}

# These change which hands or cards count, which isn't modelled: no answer beats a wrong one.
CHANGES_HANDS = {"Four Fingers", "Shortcut", "Smeared Joker", "Pareidolia"}

DEBUFFED_SUIT = {"The Goad": "Spades", "The Head": "Hearts", "The Club": "Clubs", "The Window": "Diamonds"}


@dataclass(frozen=True)
class Card:
    rank: str | None
    suit: str | None
    enhancement: str | None = None
    edition: str = "base"
    seal: str | None = None
    debuffed: bool = False

    def has_suit(self, suit: str) -> bool:
        return self.enhancement == "wild" or self.suit == suit

    @property
    def multiplies(self) -> bool:
        return not self.debuffed and (self.enhancement == "glass" or self.edition == "polychrome")

    def __str__(self) -> str:
        if self.enhancement == "stone":
            return "Stone card"
        notes = [self.enhancement, self.edition if self.edition != "base" else None]
        notes.append(f"{self.seal} seal" if self.seal else None)
        notes.append("debuffed" if self.debuffed else None)
        extra = ", ".join(n for n in notes if n)
        return _format_card(ParsedCard(self.rank, self.suit)) + (f" ({extra})" if extra else "")


@dataclass(frozen=True)
class Play:
    hand_name: str
    cards: tuple[Card, ...]
    chips: int
    mult: float

    @property
    def score(self) -> int:
        return int(self.chips * self.mult + 1e-6)


def solve(state: dict | None, levels: dict[str, int] | None = None) -> str:
    """A note for the coach with the best play, or "" when the hand can't be worked out."""
    state = state or {}
    cards = _cards(state)
    jokers = [(str(j.get("name") or ""), j.get("edition") or "base") for j in state.get("jokers") or []]
    names = {name for name, _ in jokers}
    if not 1 <= len(cards) <= MAX_HAND or names & CHANGES_HANDS:
        return ""

    run = _Run(state, jokers, levels or {})
    sizes = [5] if run.must_play_five and len(cards) >= 5 else range(1, min(5, len(cards)) + 1)
    plays = []
    for size in sizes:
        for picked in combinations(range(len(cards)), size):
            held = tuple(c for i, c in enumerate(cards) if i not in picked)
            plays.append((run.score(_good_order([cards[i] for i in picked]), held), held))
    # Fewer cards when the score is the same: the rest stay for the next hand.
    plays.sort(key=lambda p: (-p[0].score, len(p[0].cards)))
    best, held = max(
        ((run.score(order, h), h) for play, h in plays[:4] for order in permutations(play.cards)),
        key=lambda p: (p[0].score, -len(p[0].cards)),
    )
    return _describe(best, held, run, jokers, state)


class _Run:
    """Everything about the run that stays the same whichever cards are played."""

    def __init__(self, state: dict, jokers: list[tuple[str, str]], levels: dict[str, int]):
        resources, blind = state.get("resources") or {}, state.get("blind") or {}
        self.jokers, self.levels = jokers, levels
        self.hands, self.discards = resources.get("hands"), resources.get("discards")
        self.money = resources.get("money") or 0
        self.must_play_five = blind.get("name") == "The Psychic" or "play 5 cards" in str(blind.get("effect")).lower()
        self.halved = blind.get("name") == "The Flint"

    def score(self, played, held, jokers: list[tuple[str, str]] | None = None) -> Play:
        jokers = self.jokers if jokers is None else jokers
        effects = _resolve_copies(jokers)
        names = [name for name, _ in effects]
        ranked = tuple(ParsedCard(c.rank, c.suit) for c in _as_flush(played) if c.enhancement != "stone")
        hand = _classify_hand(ranked) if ranked else "High Card"
        counted = Counter(_scoring_cards(ranked, Counter(c.rank for c in ranked), hand)) if ranked else Counter()
        ranks = {c.rank for c in counted}
        scoring = []
        for card in played:
            if card.enhancement == "stone" or "Splash" in names or (card.rank in ranks):
                scoring.append(card)
        if hand == "High Card" and "Splash" not in names and ranked:
            # Two cards of the top rank would be a pair, so the rank alone finds the one that scores.
            top = max(ranked, key=lambda c: RANK_TO_STRAIGHT_VALUE[c.rank]).rank
            scoring = [c for c in played if c.enhancement == "stone" or c.rank == top]

        chips, mult = compute_hand_stats(hand, self.levels.get(hand, 1))
        if self.halved:
            chips, mult = (chips + 1) // 2, max(1, (mult + 1) // 2)
        mult = float(mult)

        first_face = next((c for c in scoring if c.rank in FACES and not c.debuffed), None)
        for index, card in enumerate(scoring):
            if card.debuffed:
                continue
            times = 1 + (card.seal == "red") + names.count("Seltzer")
            times += names.count("Hack") * (card.rank in {"2", "3", "4", "5"})
            times += names.count("Sock and Buskin") * (card.rank in FACES)
            times += names.count("Hanging Chad") * 2 * (index == 0)
            times += names.count("Dusk") * (self.hands == 1)
            for _ in range(times):
                chips += 50 if card.enhancement == "stone" else RANK_TO_CHIPS[card.rank]
                chips += 30 * (card.enhancement == "bonus") + 50 * (card.edition == "foil")
                mult += 4 * (card.enhancement == "mult") + 10 * (card.edition == "holographic")
                mult *= (2 if card.enhancement == "glass" else 1) * (1.5 if card.edition == "polychrome" else 1)
                for name in names:
                    if name in ON_SCORED and card.enhancement != "stone":
                        test, add, plus, times_x = ON_SCORED[name]
                        if test(card):
                            chips, mult = chips + add, (mult + plus) * times_x
                    elif name == "Photograph" and card is first_face:
                        mult *= 2

        fist = min((c for c in held if c.rank), key=lambda c: RANK_TO_STRAIGHT_VALUE[c.rank], default=None)
        for card in held:
            if card.debuffed:
                continue
            for _ in range(1 + (card.seal == "red") + names.count("Mime")):
                mult *= 1.5 if card.enhancement == "steel" else 1
                for name in names:
                    if name == "Baron" and card.rank == "K":
                        mult *= 1.5
                    elif name == "Shoot the Moon" and card.rank == "Q":
                        mult += 13
                    elif name == "Raised Fist" and card is fist:
                        mult += 2 * RANK_TO_CHIPS[card.rank]

        contains = _contains(hand)
        dark = all(c.has_suit("Spades") or c.has_suit("Clubs") for c in held)
        for name, edition in effects:
            chips += 50 * (edition == "foil")
            mult += 10 * (edition == "holographic")
            if name in ON_HAND:
                needs, add, plus, times_x = ON_HAND[name]
                if needs in contains:
                    chips, mult = chips + add, (mult + plus) * times_x
            elif name == "Half Joker" and len(played) <= 3:
                mult += 20
            elif name == "Abstract Joker":
                mult += 3 * len(jokers)
            elif name == "Banner":
                chips += 30 * (self.discards or 0)
            elif name == "Mystic Summit" and self.discards == 0:
                mult += 15
            elif name == "Acrobat" and self.hands == 1:
                mult *= 3
            elif name == "Blackboard" and dark:
                mult *= 3
            elif name == "Bull":
                chips += 2 * self.money
            elif name == "Bootstraps":
                mult += 2 * (self.money // 5)
            mult *= 1.5 if edition == "polychrome" else 1
        return Play(hand, tuple(played), chips, mult)


def _cards(state: dict) -> list[Card]:
    blind = (state.get("blind") or {}).get("name")
    cards = []
    for c in state.get("hand") or []:
        rank, suit, enhancement = c.get("rank"), c.get("suit"), c.get("enhancement")
        if enhancement == "stone":
            rank = suit = None
        elif rank not in RANK_TO_CHIPS or not suit:
            return []  # a hand that was only half read would give a confident wrong answer
        debuffed = (blind in DEBUFFED_SUIT and (enhancement == "wild" or suit == DEBUFFED_SUIT[blind])) or (
            blind == "The Plant" and rank in FACES
        )
        cards.append(Card(rank, suit, enhancement, c.get("edition") or "base", c.get("seal"), bool(debuffed)))
    return cards


def _as_flush(cards) -> list[Card]:
    """Wild cards take the suit of the others when that makes them all match."""
    suits = {c.suit for c in cards if c.enhancement not in ("wild", "stone")}
    if len(suits) > 1 or not any(c.enhancement == "wild" for c in cards):
        return list(cards)
    suit = next(iter(suits), "Spades")
    return [Card(c.rank, suit if c.enhancement == "wild" else c.suit, c.enhancement) for c in cards]


def _good_order(cards: list[Card]) -> tuple[Card, ...]:
    """Multiplying cards last, so they multiply everything the others added."""
    return tuple(sorted(cards, key=lambda c: c.multiplies))


def _resolve_copies(jokers: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Blueprint and Brainstorm replaced by what they copy. Their own edition stays."""

    def target(index: int, seen: frozenset[int]) -> str:
        if index in seen or index >= len(jokers):
            return ""
        name = jokers[index][0]
        if name == "Blueprint":
            return target(index + 1, seen | {index})
        if name == "Brainstorm":
            return target(0, seen | {index})
        return name

    return [(target(i, frozenset()), edition) for i, (_, edition) in enumerate(jokers)]


def _contains(hand: str) -> set[str]:
    parts = {"any"}
    if hand in {"Pair", "Two Pair", "Three of a Kind", "Full House", "Four of a Kind", "Five of a Kind", "Flush House", "Flush Five"}:
        parts.add("pair")
    if hand in {"Two Pair", "Full House", "Flush House"}:
        parts.add("two pair")
    if hand in {"Three of a Kind", "Full House", "Four of a Kind", "Five of a Kind", "Flush House", "Flush Five"}:
        parts.add("three")
    if hand in {"Four of a Kind", "Five of a Kind", "Flush Five"}:
        parts.add("four")
    if hand in {"Straight", "Straight Flush", "Royal Flush"}:
        parts.add("straight")
    if hand in {"Flush", "Straight Flush", "Royal Flush", "Flush House", "Flush Five"}:
        parts.add("flush")
    return parts


def _describe(best: Play, held: tuple[Card, ...], run: _Run, jokers: list[tuple[str, str]], state: dict) -> str:
    known = ON_SCORED.keys() | ON_HAND.keys() | SPECIAL
    left_out = [name for name, _ in jokers if name and name not in known and name not in NO_SCORE]
    level = run.levels.get(best.hand_name, 1)
    lines = [
        "**Best play, worked out in code (trust this score over your own sum):**",
        f"- Play, in this order: {', '.join(map(str, best.cards))}",
        f"- Hand: {best.hand_name}, level {level}{'' if level > 1 else ' (assumed: the level is not on screen)'}",
        f"- Score: {best.chips} chips × {best.mult:g} mult = {best.score:,}",
    ]
    if held:
        lines.append(f"- Keep in hand: {', '.join(map(str, held))}")
    if len(jokers) <= 6:
        order = max(permutations(jokers), key=lambda o: run.score(best.cards, held, list(o)).score, default=None)
        better = run.score(best.cards, held, list(order)).score if order else 0
        if better > best.score:
            lines.append(f"- With the jokers ordered {', '.join(n for n, _ in order)}, it scores {better:,}")
    if left_out:
        lines.append(f"- Not in the score, because their current value isn't known: {', '.join(dict.fromkeys(left_out))}")
    if any(c.enhancement == "lucky" and not c.debuffed for c in best.cards):
        lines.append("- Lucky's 1 in 5 chance of +20 Mult is not in the score")
    target = (state.get("blind") or {}).get("target")
    if target:
        needed = max(0, target - ((state.get("score") or {}).get("current") or 0))
        verdict = "This hand beats it" if best.score >= needed else f"This hand alone falls {needed - best.score:,} short"
        lines.append(f"- Still needed for the blind: {needed:,}. {verdict}")
    return "\n".join(lines)

