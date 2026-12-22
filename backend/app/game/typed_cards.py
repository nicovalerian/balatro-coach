"""Playing cards written in a message: "K♥", "10S", "king of hearts", "K 9 7 of hearts", "glass KH (red seal)"."""
from __future__ import annotations

import re

_SUITS = {
    "H": "Hearts", "♥": "Hearts", "♡": "Hearts", "heart": "Hearts",
    "D": "Diamonds", "♦": "Diamonds", "♢": "Diamonds", "diamond": "Diamonds",
    "C": "Clubs", "♣": "Clubs", "♧": "Clubs", "club": "Clubs",
    "S": "Spades", "♠": "Spades", "♤": "Spades", "spade": "Spades",
}
_RANKS = {"ace": "A", "king": "K", "queen": "Q", "jack": "J", "ten": "10"}
_ENHANCED = r"bonus|mult|wild|glass|steel|stone|gold|lucky"
_EDITIONS = {"foil": "foil", "holo": "holographic", "holographic": "holographic", "poly": "polychrome", "polychrome": "polychrome"}

# Lower case is fine except for aces: "as", "ah" and "ad" are words.
_SHORT = r"(?:(?P<rank>10|[2-9JQKjqk])\s?(?P<suit>[CDHScdhs♣♧♦♢♥♡♠♤])|(?P<ace>A)\s?(?P<acesuit>[CDHS♣♧♦♢♥♡♠♤]))"
_ONE = r"(?:10|[2-9]|ace|king|queen|jack|ten|[JQKA])"
_LONG = rf"(?P<ranks>{_ONE}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s+){_ONE})*)\s+of\s+(?P<word>heart|diamond|club|spade)s?"
_CARD = re.compile(rf"(?<![A-Za-z0-9$])(?:{_SHORT}|(?i:{_LONG}))(?![A-Za-z0-9])")
_LEADING = re.compile(rf"((?:\b(?:{_ENHANCED}|foil|holo(?:graphic)?|poly(?:chrome)?|red seal|debuffed)\b[\s,]*)+)$", re.I)
_TRAILING = re.compile(r"\s*[(\[]([^)\]]*)[)\]]")


def typed_cards(message: str) -> list[dict]:
    """The cards in the order they appear, in the shape a screenshot's hand has."""
    cards = []
    for match in _CARD.finditer(message):
        suit = _SUITS[(match["suit"] or match["acesuit"] or "").upper() or match["word"].lower()]
        if match["ranks"]:
            ranks = [_RANKS.get(r.lower(), r.upper()) for r in re.findall(rf"\b{_ONE}\b", match["ranks"], re.I)]
        else:
            ranks = [(match["rank"] or match["ace"]).upper()]
        before = _LEADING.search(message[: match.start()])
        after = _TRAILING.match(message[match.end() :])
        notes = f"{before.group(1) if before else ''} {after.group(1) if after else ''}".lower()
        cards += [{"rank": rank, "suit": suit, **_modifiers(notes)} for rank in ranks]
    return cards


def _modifiers(notes: str) -> dict:
    seal = re.search(r"\b(gold|red|blue|purple) seal\b", notes)
    rest = re.sub(r"\b\w+ seal\b", "", notes)
    enhancement = re.search(rf"\b({_ENHANCED})\b", rest)
    edition = re.search(rf"\b({'|'.join(_EDITIONS)})\b", rest)
    return {
        "enhancement": enhancement.group(1) if enhancement else None,
        "edition": _EDITIONS[edition.group(1)] if edition else "base",
        "seal": seal.group(1) if seal else None,
        "debuffed": "debuffed" in notes,
    }
