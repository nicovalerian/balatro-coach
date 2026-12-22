"""
Works out the best play for a hand, and its exact score.

Models pick sensible cards but get long sums wrong, so the sum is done here, in the order the game
does it: every play of one to five cards, with enhancements, editions, seals, boss blinds and all
150 jokers. Each joker is in exactly one of the groups below (tests/test_play_solver.py checks).

Some jokers depend on something a screenshot may not show, such as how far one has grown. When the
value was read or typed it is used. When it wasn't, the joker is left out and named, with what the
player can say to have it counted.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import combinations, permutations

from ..game.rules import RULES
from .hand_eval import RANK_TO_CHIPS, RANK_TO_STRAIGHT_VALUE, compute_hand_stats

SYMBOLS = {"Spades": "♠", "Hearts": "♥", "Diamonds": "♦", "Clubs": "♣"}
FACES = {"J", "Q", "K"}
MAX_HAND = 12

# ── The jokers ────────────────────────────────────────────────────────────────

# Each time a card of this suit scores: suit, chips, mult
ON_SUIT = {
    "Greedy Joker": ("Diamonds", 0, 3),
    "Lusty Joker": ("Hearts", 0, 3),
    "Wrathful Joker": ("Spades", 0, 3),
    "Gluttonous Joker": ("Clubs", 0, 3),
    "Arrowhead": ("Spades", 50, 0),
    "Onyx Agate": ("Clubs", 0, 7),
}

# Each time a card of these ranks scores: ranks, chips, mult, x mult
ON_RANK = {
    "Even Steven": ({"2", "4", "6", "8", "10"}, 0, 4, 1),
    "Odd Todd": ({"A", "3", "5", "7", "9"}, 31, 0, 1),
    "Scholar": ({"A"}, 20, 4, 1),
    "Walkie Talkie": ({"10", "4"}, 10, 4, 1),
    "Fibonacci": ({"A", "2", "3", "5", "8"}, 0, 8, 1),
    "Triboulet": ({"K", "Q"}, 0, 0, 2),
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

# Jokers that show a number: what kind it is, and what a player would call it
GROWS = {
    "Ceremonial Dagger": "mult", "Green Joker": "mult", "Ride the Bus": "mult", "Red Card": "mult",
    "Flash Card": "mult", "Popcorn": "mult", "Spare Trousers": "mult", "Fortune Teller": "mult",
    "Swashbuckler": "mult", "Erosion": "mult", "Supernova": "mult",
    "Runner": "chips", "Ice Cream": "chips", "Square Joker": "chips", "Castle": "chips",
    "Stone Joker": "chips", "Wee Joker": "chips", "Blue Joker": "chips",
    "Joker Stencil": "xmult", "Steel Joker": "xmult", "Constellation": "xmult", "Madness": "xmult",
    "Vampire": "xmult", "Hologram": "xmult", "Obelisk": "xmult", "Lucky Cat": "xmult", "Ramen": "xmult",
    "Campfire": "xmult", "Throwback": "xmult", "Glass Joker": "xmult", "Hit the Road": "xmult",
    "Canio": "xmult", "Yorick": "xmult",
}

# Jokers that are either on or off for this hand: the X Mult, and what decides it
SWITCHED = {
    "Loyalty Card": (4, "whether this is its 6th hand"),
    "Driver's License": (3, "whether the deck has 16 enhanced cards"),
    "Card Sharp": (3, "whether this hand type was already played this round"),
}

# Jokers that name a suit or card on their face
NAMES_A_CARD = {"Ancient Joker": "its suit this round", "The Idol": "its card this round"}

# These change which cards count or how, for the whole hand. Copying them does nothing.
PASSIVE = {"Four Fingers", "Shortcut", "Smeared Joker", "Splash", "Pareidolia", "Oops! All 6s"}

# Each has its own few lines in the code below.
SPECIAL = {
    "Half Joker", "Abstract Joker", "Banner", "Mystic Summit", "Acrobat", "Blackboard", "Bull", "Bootstraps",
    "Photograph", "Scary Face", "Smiley Face", "Hanging Chad", "Hack", "Sock and Buskin", "Seltzer", "Dusk",
    "Baron", "Shoot the Moon", "Raised Fist", "Mime", "Blueprint", "Brainstorm", "Bloodstone", "Hiker",
    "Misprint", "Flower Pot", "Seeing Double", "Baseball Card", "Midas Mask", "Space Joker", "Chicot",
    "Rough Gem", "Golden Ticket",
}

# These never change the score of the hand being played.
NO_SCORE = {
    "Credit Card", "Chaos the Clown", "Delayed Gratification", "Golden Joker", "Egg", "Burglar", "Juggler",
    "Drunkard", "Certificate", "Trading Card", "Mail-In Rebate", "To the Moon", "Hallucination", "Cartomancer",
    "Astronomer", "Riff-Raff", "Reserved Parking", "Business Card", "Faceless Joker", "To Do List", "Rocket",
    "Cloud 9", "Satellite", "Gift Card", "Turtle Bean", "Troubadour", "Merry Andy", "Mr. Bones", "Luchador",
    "Diet Cola", "Perkeo", "Burnt Joker", "Marble Joker", "DNA", "Sixth Sense", "Superposition", "Séance",
    "Vagabond", "Invisible Joker", "Showman", "8 Ball", "Matador",
}

# ── Everything else that scores ───────────────────────────────────────────────

DEBUFFED_SUIT = {"The Goad": "Spades", "The Head": "Hearts", "The Club": "Clubs", "The Window": "Diamonds"}
SAME_COLOUR = {"Hearts": "Diamonds", "Diamonds": "Hearts", "Spades": "Clubs", "Clubs": "Spades"}
PLANET_HAND = {
    "Pluto": "High Card", "Mercury": "Pair", "Uranus": "Two Pair", "Venus": "Three of a Kind", "Saturn": "Straight",
    "Jupiter": "Flush", "Earth": "Full House", "Mars": "Four of a Kind", "Neptune": "Straight Flush",
    "Planet X": "Five of a Kind", "Ceres": "Flush House", "Eris": "Flush Five",
}
BOSS_NOTES = {
    "The Psychic": "The Psychic: a play of fewer than 5 cards scores nothing",
    "The Hook": "The Hook discards 2 random held cards before the hand scores, so anything held cards add may be lost",
    "The Eye": "The Eye: a hand type already played this round scores nothing, so check it hasn't been used",
    "The Mouth": "The Mouth: only the first hand type played this round scores, so check it is this one",
    "The Ox": "The Ox takes all your money if this is your most played hand type",
}


@dataclass(frozen=True)
class Card:
    rank: str | None
    suit: str | None
    enhancement: str | None = None
    edition: str = "base"
    seal: str | None = None
    debuffed: bool = False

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
        return f"{self.rank}{SYMBOLS[self.suit]}" + (f" ({extra})" if extra else "")


@dataclass(frozen=True)
class OwnedJoker:
    name: str
    edition: str = "base"
    debuffed: bool = False
    value: float | None = None  # the number the joker shows, for GROWS
    active: bool | None = None  # for SWITCHED
    suit: str | None = None  # for NAMES_A_CARD
    rank: str | None = None


@dataclass(frozen=True)
class Play:
    hand_name: str
    cards: tuple[Card, ...]
    chips: float
    mult: float
    score: int


@dataclass
class _Hand:
    """What a set of played cards makes."""

    name: str
    contains: set[str] = field(default_factory=set)
    scoring: list[int] = field(default_factory=list)  # places in the played cards, left to right


def solve(
    state: dict | None,
    levels: dict[str, int] | None = None,
    times_played: dict[str, int] | None = None,
    only: list[int] | None = None,
) -> Answer | None:
    """The best play and its score, or None when the hand can't be worked out.

    only: places in the hand of the cards the player asked about, to score just that play.
    """
    state = state or {}
    jokers = _jokers(state)
    run = _Run(state, jokers, levels or {}, times_played or {})
    cards = _cards(state, run)
    if not 1 <= len(cards) <= MAX_HAND:
        return None

    if only:
        picks = [tuple(only)]
    else:
        sizes = [5] if run.must_play_five and len(cards) >= 5 else range(1, min(5, len(cards)) + 1)
        picks = [pick for size in sizes for pick in combinations(range(len(cards)), size)]
    plays = []
    for picked in picks:
        held = tuple(c for i, c in enumerate(cards) if i not in picked)
        plays.append((run.score(_good_order([cards[i] for i in picked]), held), held))
    # Fewer cards when the score is the same: the rest stay for the next hand.
    plays.sort(key=lambda p: (-p[0].score, len(p[0].cards)))
    best, held = max(
        ((run.score(order, h), h) for play, h in plays[:4] for order in permutations(play.cards)),
        key=lambda p: (p[0].score, -len(p[0].cards)),
    )
    return Answer(best, held, run, state, asked=bool(only))


class _Run:
    """Everything about the run that stays the same whichever cards are played."""

    def __init__(self, state: dict, jokers: list[OwnedJoker], levels: dict[str, int], times_played: dict[str, int]):
        resources, blind = state.get("resources") or {}, state.get("blind") or {}
        self.jokers, self.levels, self.times_played = jokers, levels, times_played
        self.hands, self.discards = resources.get("hands"), resources.get("discards")
        self.money = resources.get("money")
        self.deck_left, self.deck_total = state.get("deck_left"), state.get("deck_total")
        self.joker_slots = state.get("joker_slots")
        self.start_size = 40 if state.get("deck") == "Abandoned Deck" else 52
        self.plasma = state.get("deck") == "Plasma Deck"

        working = Counter(j.name for j in jokers if not j.debuffed)
        self.four_fingers, self.shortcut = working["Four Fingers"] > 0, working["Shortcut"] > 0
        self.smeared, self.splash = working["Smeared Joker"] > 0, working["Splash"] > 0
        self.pareidolia, self.sixes = working["Pareidolia"] > 0, working["Oops! All 6s"]
        self.boss = "" if working["Chicot"] else str(blind.get("name") or "")
        effect = "" if working["Chicot"] else str(blind.get("effect") or "").lower()
        self.must_play_five = self.boss == "The Psychic" or "play 5 cards" in effect
        self.halved = self.boss == "The Flint"
        self.planets = Counter()
        if "Observatory" in (state.get("vouchers") or []):
            self.planets.update(PLANET_HAND.get(c.get("name"), "") for c in state.get("consumables") or [])

    def level_of(self, hand: str) -> int:
        """A Royal Flush is a Straight Flush to the game, so they share a level."""
        names = ("Royal Flush", "Straight Flush") if hand == "Royal Flush" else (hand,)
        return max(self.levels.get(name, 1) for name in names)

    # ── What counts as what ───────────────────────────────────────────────────

    def is_suit(self, card: Card, suit: str, in_flush: bool = False) -> bool:
        """in_flush: the game ignores a debuff when it looks for flushes, except on Wild cards."""
        if card.enhancement == "stone" or (card.debuffed and not in_flush):
            return False
        if card.enhancement == "wild" and not card.debuffed:
            return True
        return card.suit == suit or (self.smeared and card.suit == SAME_COLOUR[suit])

    def is_face(self, card: Card) -> bool:
        return not card.debuffed and (card.rank in FACES or self.pareidolia)

    def happens(self, one_in: int, lucky: bool) -> bool:
        """Whether a 1 in N chance comes off: always when Oops! All 6s makes it certain."""
        return lucky or 2**self.sixes >= one_in

    def shown(self, joker: OwnedJoker, hand: str = "") -> float | None:
        """The number on a joker that shows one, worked out from the board where possible."""
        if joker.value is not None:
            return joker.value
        if joker.name == "Supernova" and hand in self.times_played:
            return self.times_played[hand]
        if joker.name == "Blue Joker" and self.deck_left is not None:
            return 2 * self.deck_left
        if joker.name == "Erosion" and self.deck_total is not None:
            return 4 * max(0, self.start_size - self.deck_total)
        if joker.name == "Joker Stencil" and self.joker_slots is not None:
            stencils = sum(j.name == "Joker Stencil" for j in self.jokers)
            return max(1, self.joker_slots - len(self.jokers) + stencils)
        return None

    def missing(self, joker: OwnedJoker, hand: str) -> str | None:
        """What has to be known before this joker can be counted, if anything."""
        name = joker.name
        if joker.debuffed:
            return None
        if name in GROWS and self.shown(joker, hand) is None:
            return "times this hand was played" if name == "Supernova" else "its current value"
        if name in SWITCHED and joker.active is None:
            return SWITCHED[name][1]
        if name in NAMES_A_CARD and (joker.suit is None or (name == "The Idol" and joker.rank is None)):
            return NAMES_A_CARD[name]
        if name in ("Bull", "Bootstraps") and self.money is None:
            return "your money"
        if name in ("Banner", "Mystic Summit") and self.discards is None:
            return "discards left"
        if name in ("Acrobat", "Dusk") and self.hands is None:
            return "hands left"
        return None

    # ── Which hand it is ──────────────────────────────────────────────────────

    def hand_of(self, played: tuple[Card, ...]) -> _Hand:
        """The best poker hand in the played cards, found the way the game finds it."""
        need = 4 if self.four_fingers else 5
        ranked = [i for i, c in enumerate(played) if c.enhancement != "stone" and c.rank]
        groups: dict[str, list[int]] = {}
        for i in ranked:
            groups.setdefault(played[i].rank, []).append(i)
        by_size: dict[int, list[list[int]]] = {}
        for rank in sorted(groups, key=lambda r: -RANK_TO_STRAIGHT_VALUE[r]):
            by_size.setdefault(len(groups[rank]), []).append(groups[rank])
        fives, fours, threes, twos = (by_size.get(n, []) for n in (5, 4, 3, 2))

        flush: list[int] = []
        for suit in ("Spades", "Hearts", "Clubs", "Diamonds"):
            same = [i for i, c in enumerate(played) if self.is_suit(c, suit, in_flush=True)]
            if len(same) >= need:
                flush = same
                break
        straight = self._straight(played, groups, need)

        contains = {"any"}
        if fives or fours or threes or twos:
            contains.add("pair")
        if fives or fours or threes:
            contains.add("three")
        if fives or fours:
            contains.add("four")
        if len(twos) == 2 or (threes and twos):
            contains.add("two pair")
        if flush:
            contains.add("flush")
        if straight:
            contains.add("straight")

        if fives and flush:
            name, scoring = "Flush Five", fives[0]
        elif threes and twos and flush:
            name, scoring = "Flush House", threes[0] + twos[0]
        elif fives:
            name, scoring = "Five of a Kind", fives[0]
        elif flush and straight:
            scoring = sorted({*flush, *straight})
            royal = all(played[i].rank in {"10", "J", "Q", "K", "A"} for i in scoring)
            name = "Royal Flush" if royal else "Straight Flush"
        elif fours:
            name, scoring = "Four of a Kind", fours[0]
        elif threes and twos:
            name, scoring = "Full House", threes[0] + twos[0]
        elif flush:
            name, scoring = "Flush", flush
        elif straight:
            name, scoring = "Straight", straight
        elif threes:
            name, scoring = "Three of a Kind", threes[0]
        elif len(twos) == 2:
            name, scoring = "Two Pair", twos[0] + twos[1]
        elif twos:
            name, scoring = "Pair", twos[0]
        else:
            name, scoring = "High Card", ranked and [max(ranked, key=lambda i: RANK_TO_STRAIGHT_VALUE[played[i].rank])]
        always = range(len(played)) if self.splash else (i for i, c in enumerate(played) if c.enhancement == "stone")
        return _Hand(name, contains, sorted({*scoring, *always}))

    def _straight(self, played: tuple[Card, ...], groups: dict[str, list[int]], need: int) -> list[int]:
        by_value = {RANK_TO_STRAIGHT_VALUE[rank]: places for rank, places in groups.items()}
        run: list[int] = []
        length, skipped, found = 0, False, False
        for value in range(1, 15):
            places = by_value.get(14 if value == 1 else value)
            if places:
                length, skipped = length + 1, False
                run += places
            elif self.shortcut and not skipped and value != 14:
                skipped = True
            elif found:
                break
            else:
                length, skipped, run = 0, False, []
            found = found or length >= need
        return sorted(set(run)) if found else []

    # ── The score ─────────────────────────────────────────────────────────────

    def score(self, played, held, jokers: list[OwnedJoker] | None = None, lucky: bool = False) -> Play:
        """lucky: every chance effect comes off. Otherwise none do, bar those that are certain."""
        jokers = self.jokers if jokers is None else jokers
        hand = self.hand_of(played)
        scoring = [played[i] for i in hand.scoring]
        effects = [e if e and self.missing(e[1], hand.name) is None else None for e in _resolve_copies(jokers)]
        acting = Counter(e[1].name for e in effects if e)
        money = (self.money or 0) - (len(played) if self.boss == "The Tooth" else 0)

        # Before scoring: these change the cards themselves, so what they take away never scores.
        eaten = 0
        for joker in jokers:
            if joker.name == "Midas Mask" and not joker.debuffed:
                scoring = [replace(c, enhancement="gold") if self.is_face(c) else c for c in scoring]
            elif joker.name == "Vampire" and not joker.debuffed:
                eaten = sum(c.enhancement is not None and not c.debuffed for c in scoring)
                scoring = [c if c.debuffed else replace(c, enhancement=None) for c in scoring]

        level = max(1, self.level_of(hand.name) - (self.boss == "The Arm"))
        level += acting["Space Joker"] if acting["Space Joker"] and self.happens(4, lucky) else 0
        chips, mult = compute_hand_stats(hand.name, level)
        if self.halved:
            chips, mult = (chips + 1) // 2, max(1, (mult + 1) // 2)
        mult = float(mult)

        # Played cards, left to right
        first_face = next((i for i, c in enumerate(scoring) if self.is_face(c)), None)
        lucky_hits = twos_scored = 0
        for index, card in enumerate(scoring):
            if card.debuffed:
                continue
            times = 1 + (card.seal == "red") + acting["Seltzer"]
            times += acting["Hack"] * (card.rank in {"2", "3", "4", "5"})
            times += acting["Sock and Buskin"] * self.is_face(card)
            times += acting["Hanging Chad"] * 2 * (index == 0)
            times += acting["Dusk"] * (self.hands == 1)
            for again in range(times):
                chips += 50 if card.enhancement == "stone" else RANK_TO_CHIPS.get(card.rank, 0)
                chips += 30 * (card.enhancement == "bonus") + 5 * acting["Hiker"] * again
                mult += 4 * (card.enhancement == "mult")
                if card.enhancement == "lucky" and self.happens(5, lucky):
                    mult += 20
                    lucky_hits += 1
                mult *= 2 if card.enhancement == "glass" else 1
                chips += 50 * (card.edition == "foil")
                mult += 10 * (card.edition == "holographic")
                mult *= 1.5 if card.edition == "polychrome" else 1
                money += 3 * (card.seal == "gold")
                twos_scored += card.rank == "2"
                for effect in effects:
                    if not effect:
                        continue
                    joker = effect[1]
                    name = joker.name
                    if name in ON_SUIT:
                        suit, add, plus = ON_SUIT[name]
                        if self.is_suit(card, suit):
                            chips, mult = chips + add, mult + plus
                    elif name in ON_RANK:
                        ranks, add, plus, times_x = ON_RANK[name]
                        if card.rank in ranks:
                            chips, mult = chips + add, (mult + plus) * times_x
                    elif name == "Scary Face":
                        chips += 30 * self.is_face(card)
                    elif name == "Smiley Face":
                        mult += 5 * self.is_face(card)
                    elif name == "Photograph":
                        mult *= 2 if index == first_face else 1
                    elif name == "Bloodstone":
                        mult *= 1.5 if self.is_suit(card, "Hearts") and self.happens(2, lucky) else 1
                    elif name == "Ancient Joker":
                        mult *= 1.5 if self.is_suit(card, joker.suit) else 1
                    elif name == "The Idol":
                        mult *= 2 if card.rank == joker.rank and self.is_suit(card, joker.suit) else 1
                    elif name == "Rough Gem":
                        money += self.is_suit(card, "Diamonds")
                    elif name == "Golden Ticket":
                        money += 4 * (card.enhancement == "gold")

        # Held cards, left to right. Raised Fist looks at the rightmost of the lowest rank.
        ranks = [(RANK_TO_STRAIGHT_VALUE[c.rank], -i) for i, c in enumerate(held) if c.rank]
        fist = -min(ranks)[1] if ranks else None
        for index, card in enumerate(held):
            if card.debuffed:
                continue
            for _ in range(1 + (card.seal == "red") + acting["Mime"]):
                mult *= 1.5 if card.enhancement == "steel" else 1
                for effect in effects:
                    name = effect[1].name if effect else ""
                    if name == "Baron" and card.rank == "K":
                        mult *= 1.5
                    elif name == "Shoot the Moon" and card.rank == "Q":
                        mult += 13
                    elif name == "Raised Fist" and index == fist:
                        mult += 2 * RANK_TO_CHIPS[card.rank]

        # Jokers, left to right, then planets under Observatory
        for joker, effect in zip(jokers, effects):
            if not joker.debuffed:
                chips += 50 * (joker.edition == "foil")
                mult += 10 * (joker.edition == "holographic")
            if effect:
                actor = effect[1]
                name = actor.name
                if name in ON_HAND:
                    needs, add, plus, times_x = ON_HAND[name]
                    if needs in hand.contains:
                        chips, mult = chips + add, (mult + plus) * times_x
                elif name in GROWS:
                    value = self.shown(actor, hand.name)
                    if name == "Runner":
                        value += 15 * ("straight" in hand.contains)
                    elif name == "Square Joker":
                        value += 4 * (len(played) == 4)
                    elif name == "Wee Joker":
                        value += 8 * twos_scored
                    elif name == "Spare Trousers":
                        value += 2 * ("two pair" in hand.contains)
                    elif name in ("Green Joker", "Supernova"):
                        value += 1
                    elif name == "Ride the Bus":
                        value = 0 if first_face is not None else value + 1
                    elif name == "Vampire":
                        value += 0.1 * eaten
                    elif name == "Lucky Cat":
                        value += 0.25 * lucky_hits
                    if GROWS[name] == "chips":
                        chips += value
                    elif GROWS[name] == "mult":
                        mult += value
                    else:
                        mult *= max(1, value)
                elif name in SWITCHED:
                    mult *= SWITCHED[name][0] if actor.active else 1
                elif name == "Half Joker":
                    mult += 20 * (len(played) <= 3)
                elif name == "Abstract Joker":
                    mult += 3 * len(jokers)
                elif name == "Banner":
                    chips += 30 * self.discards
                elif name == "Mystic Summit":
                    mult += 15 * (self.discards == 0)
                elif name == "Acrobat":
                    mult *= 3 if self.hands == 1 else 1
                elif name == "Blackboard":
                    dark = all(self.is_suit(c, "Spades", True) or self.is_suit(c, "Clubs", True) for c in held)
                    mult *= 3 if dark else 1
                elif name == "Bull":
                    chips += 2 * max(0, money)
                elif name == "Bootstraps":
                    mult += 2 * max(0, money // 5)
                elif name == "Misprint":
                    mult += 23 * lucky
                elif name == "Flower Pot":
                    mult *= 3 if self._every_suit(scoring) else 1
                elif name == "Seeing Double":
                    mult *= 2 if self._club_and_other(scoring) else 1
            uncommon = RULES.get(joker.name, {}).get("rarity") == "Uncommon"
            mult *= 1.5 ** sum(bool(e) and e[1].name == "Baseball Card" for e in effects) if uncommon else 1
            mult *= 1.5 if joker.edition == "polychrome" and not joker.debuffed else 1
        level_hand = "Straight Flush" if hand.name == "Royal Flush" else hand.name
        mult *= 1.5 ** self.planets[level_hand]

        if self.plasma:
            chips = mult = (chips + mult) // 2
        return Play(hand.name, tuple(played), chips, mult, int(chips * mult + 1e-6))

    def _every_suit(self, scoring: list[Card]) -> bool:
        missing = ["Hearts", "Diamonds", "Spades", "Clubs"]
        # Wild cards fill whatever is left. A debuffed one counts for nothing.
        for card in sorted(scoring, key=lambda c: c.enhancement == "wild"):
            if card.enhancement == "wild" and card.debuffed:
                continue
            suit = next((s for s in missing if self.is_suit(card, s, in_flush=True)), None)
            if suit:
                missing.remove(suit)
        return not missing

    def _club_and_other(self, scoring: list[Card]) -> bool:
        plain = [c for c in scoring if c.enhancement != "wild"]
        wilds = sum(c.enhancement == "wild" and not c.debuffed for c in scoring)
        clubs = any(self.is_suit(c, "Clubs") for c in plain)
        others = any(self.is_suit(c, s) for c in plain for s in ("Hearts", "Diamonds", "Spades"))
        return (not clubs) + (not others) <= wilds


@dataclass
class Answer:
    """What the solver found, as a note for the coach and a line for the player."""

    best: Play
    held: tuple[Card, ...]
    run: _Run
    state: dict
    asked: bool = False  # the player named the cards, so this isn't necessarily the best play

    def left_out(self) -> dict[str, str]:
        """The jokers the score doesn't count, and why."""
        out: dict[str, str] = {}
        for joker in self.run.jokers:
            if joker.name not in RULES:
                out.setdefault(joker.name or "an unidentified joker", "not recognised")
            elif reason := self.run.missing(joker, self.best.hand_name):
                out.setdefault(joker.name, f"needs {reason}")
        return out

    def summary(self) -> str:
        best, level = self.best, self.run.level_of(self.best.hand_name)
        leaves_out = self.left_out()
        without = f" *(without {', '.join(leaves_out)})*" if leaves_out else ""
        return (
            f"> **{'That play' if self.asked else 'Best play'}:** {best.hand_name}"
            f"{f' *(Lvl {level})*' if level > 1 else ''}: {', '.join(map(str, best.cards))}\n"
            f"> **Score:** {best.chips:g} × {best.mult:g} = **{best.score:,}**{without}"
        )

    def note(self) -> str:
        best, held, run, jokers = self.best, self.held, self.run, self.run.jokers
        level = run.level_of(best.hand_name)
        title = "The play asked about" if self.asked else "Best play"
        lines = [
            f"**{title}, worked out in code (trust this score over your own sum):**",
            f"- Play, in this order: {', '.join(map(str, best.cards))}",
            f"- Hand: {best.hand_name}, level {level}{'' if best.hand_name in run.levels else ' (assumed: the level is not on screen)'}",
            f"- Score: {best.chips:g} chips × {best.mult:g} mult = {best.score:,}",
        ]
        if held:
            lines.append(f"- Keep in hand: {', '.join(map(str, held))}")
        top = run.score(best.cards, held, lucky=True).score
        if top > best.score:
            lines.append(f"- That counts no lucky rolls. If every chance effect lands, it scores {top:,}")
        if len(jokers) <= 6:
            order = max(permutations(jokers), key=lambda o: run.score(best.cards, held, list(o)).score, default=None)
            better = run.score(best.cards, held, list(order)).score if order else 0
            if better > best.score:
                lines.append(f"- With the jokers ordered {', '.join(j.name for j in order)}, it scores {better:,}")
        if left_out := self.left_out():
            listed = ", ".join(f"{name} ({why})" for name, why in left_out.items())
            lines.append(f"- Not in the score, so it can only be higher: {listed}. Typing what it needs gives the exact score")
        if run.boss in BOSS_NOTES:
            lines.append(f"- {BOSS_NOTES[run.boss]}")
        target = (self.state.get("blind") or {}).get("target")
        if target:
            needed = max(0, target - ((self.state.get("score") or {}).get("current") or 0))
            short = f"This hand alone falls {needed - best.score:,} short"
            verdict = "This hand beats it" if best.score >= needed else short
            lines.append(f"- Still needed for the blind: {needed:,}. {verdict}")
        return "\n".join(lines)


def _jokers(state: dict) -> list[OwnedJoker]:
    return [
        OwnedJoker(
            name=str(j.get("name") or ""),
            edition=j.get("edition") or "base",
            debuffed=bool(j.get("debuffed")),
            value=j["value"] if isinstance(j.get("value"), (int, float)) else None,
            active=j["active"] if isinstance(j.get("active"), bool) else None,
            suit=j["suit"] if j.get("suit") in SYMBOLS else None,
            rank=j["rank"] if j.get("rank") in RANK_TO_CHIPS else None,
        )
        for j in state.get("jokers") or []
    ]


def _cards(state: dict, run: _Run) -> list[Card]:
    cards = []
    for c in state.get("hand") or []:
        rank, suit, enhancement = c.get("rank"), c.get("suit"), c.get("enhancement")
        if enhancement == "stone":
            rank = suit = None
        elif rank not in RANK_TO_CHIPS or suit not in SYMBOLS:
            return []  # a hand that was only half read would give a confident wrong answer
        card = Card(rank, suit, enhancement, c.get("edition") or "base", c.get("seal"))
        debuffed = bool(c.get("debuffed")) or run.boss == "Verdant Leaf"
        if run.boss in DEBUFFED_SUIT:
            debuffed = debuffed or run.is_suit(card, DEBUFFED_SUIT[run.boss])
        elif run.boss == "The Plant":
            debuffed = debuffed or run.is_face(card)
        cards.append(replace(card, debuffed=debuffed))
    return cards


def _good_order(cards: list[Card]) -> tuple[Card, ...]:
    """Multiplying cards last, so they multiply everything the others added."""
    return tuple(sorted(cards, key=lambda c: c.multiplies))


def _resolve_copies(jokers: list[OwnedJoker]) -> list[tuple[int, OwnedJoker] | None]:
    """The joker each one acts as: itself, or what Blueprint and Brainstorm copy. None acts as nothing."""

    def target(index: int, seen: frozenset[int]) -> tuple[int, OwnedJoker] | None:
        if index in seen or index >= len(jokers) or jokers[index].debuffed:
            return None
        name = jokers[index].name
        if name == "Blueprint":
            return target(index + 1, seen | {index})
        if name == "Brainstorm":
            return target(0, seen | {index})
        return (index, jokers[index])

    return [target(i, frozenset()) for i in range(len(jokers))]
