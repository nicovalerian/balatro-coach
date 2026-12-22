"""
What the player typed about the run, and what is in a joker's description panel.

A screenshot rarely shows how far a joker has grown, so "Yorick is at X3" or "Green Joker +12"
is what lets the solver count it.
"""
from __future__ import annotations

import re

from ..llm.play_solver import GROWS, NAMES_A_CARD, SWITCHED
from .rules import RULES, find_names
from .typed_cards import typed_cards

_SUITS = {"heart": "Hearts", "diamond": "Diamonds", "club": "Clubs", "spade": "Spades"}
_SYMBOLS = {"♥": "Hearts", "♡": "Hearts", "♦": "Diamonds", "♢": "Diamonds", "♣": "Clubs", "♧": "Clubs", "♠": "Spades", "♤": "Spades"}
_RANKS = {"ace": "A", "king": "K", "queen": "Q", "jack": "J", "ten": "10"}
_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_TIMES = re.compile(rf"[x×]\s*({_NUMBER})|({_NUMBER})\s*[x×]", re.I)
_PLUS = re.compile(rf"\+?\s*({_NUMBER})")
# Words that may stand between a joker's name and its number
_FILLER = r"(?:\s|[:=(~]|\b(?:is|are|at|on|has|now|currently|giving|gives|worth|with|a|an|my|its|it's|sits|up|to|of|about)\b)*"

# A joker the player is only thinking about isn't one they own.
_NOT_OWNED = re.compile(r"\b(?:buy|buying|take|taking|pick|swap|replace|instead of|get|add|want|if i had|shop)\b[^.;\n]*$", re.I)


def joker_details(name: str, text: str, panel: bool = False) -> dict:
    """What a text says about this joker's value. panel: the text is the card's own description."""
    if panel and "currently" in text.lower():
        text = text[text.lower().index("currently") :]
    elif panel and name in GROWS and name not in ("Ice Cream", "Popcorn", "Ramen"):
        return {}  # "gains +1 Mult per hand" is not its value
    if name in GROWS:
        match = _TIMES.search(text) if GROWS[name] == "xmult" else _PLUS.search(text)
        if not match and GROWS[name] == "xmult":
            match = _PLUS.search(text)
        number = next((g for g in match.groups() if g), None) if match else None
        return {"value": float(number.replace(",", ""))} if number else {}
    if name in SWITCHED:
        if panel and name == "Driver's License":
            count = _PLUS.search(text)
            return {"active": float(count.group(1)) >= 16} if count else {}
        if panel and name == "Loyalty Card":
            return {"active": "active" in text.lower()} if re.search(r"active|remaining", text, re.I) else {}
        if re.search(r"\binactive\b|\bnot (?:active|ready|on|up)\b|\bremaining\b|\boff\b", text, re.I):
            return {"active": False}
        if re.search(r"\bactive\b|\bready\b|\bon\b|\bcharged\b", text, re.I):
            return {"active": True}
    if name in NAMES_A_CARD:
        suit = next((full for word, full in _SUITS.items() if word in text.lower()), None)
        suit = suit or next((full for symbol, full in _SYMBOLS.items() if symbol in text), None)
        rank = re.search(r"\b(10|[2-9]|[JQKA]|ace|king|queen|jack)(?:s\b|\b|(?=[♥♦♣♠]))", text, re.I)
        found = {"suit": suit} if suit else {}
        if rank and suit and name == "The Idol":
            found["rank"] = _RANKS.get(rank.group(1).lower(), rank.group(1).upper())
        return found
    return {}


def typed_details(message: str) -> dict[str, dict]:
    """{joker: details} for every joker the message gives a value for."""
    found: dict[str, dict] = {}
    names = find_names(message)
    for i, (name, start, end) in enumerate(names):
        if name not in GROWS and name not in SWITCHED and name not in NAMES_A_CARD:
            continue
        stop = names[i + 1][1] if i + 1 < len(names) else len(message)
        after = re.split(r"[;\n]|\.\s|\band\b", message[end:stop])[0][:60]
        details = {}
        if name in GROWS:
            pattern = rf"^{_FILLER}(?:[x×]\s*{_NUMBER}|\+?\s*{_NUMBER}\s*[x×]?)(?!\s*(?:\$|dollars|cards|hands))"
            if match := re.match(pattern, after, re.I):
                details = joker_details(name, match.group())
            elif match := re.search(rf"(?:[x×]\s*{_NUMBER}|{_NUMBER}\s*[x×]|\+\s*{_NUMBER}(?:\s*(?:mult|chips))?)\s*$", message[:start], re.I):
                details = joker_details(name, match.group())
        else:
            details = joker_details(name, after)
        if details:
            found[name] = details
    return found


def board_for(message: str, state: dict | None, earlier: str = "") -> tuple[dict, list[int] | None]:
    """(the board to score, the places in its hand of the cards asked about, if the player named a play)

    Starts from the screenshot's game state, or from nothing, and fills in what the player typed.
    earlier: what they typed before in the same conversation, for the jokers they listed.
    """
    said = f"{earlier}\n{message}"
    names = [name for name, _, _ in find_names(message)]
    if state:
        board = dict(state)
    else:
        owned = [
            name
            for name, start, _ in find_names(said)
            if RULES[name]["kind"] == "joker" and not _NOT_OWNED.search(said[:start])
        ]
        blinds = [n for n in names if RULES[n]["kind"] == "blind" and n not in ("Small Blind", "Big Blind")]
        board = {
            # Naming a joker in two messages doesn't mean owning two.
            "jokers": [{"name": name, "edition": "base"} for name in dict.fromkeys(owned)],
            "blind": {"name": blinds[0]} if len(blinds) == 1 else {},
            "resources": _typed_resources(message),
        }
    details = {**typed_details(earlier), **typed_details(message)}
    board["jokers"] = [{**j, **details.get(str(j.get("name")), {})} for j in board.get("jokers") or []]
    board["jokers"] = _in_typed_places(board["jokers"], said)
    if decks := [n for n in names if RULES[n]["kind"] == "deck"]:
        board["deck"] = decks[0]
    vouchers = [n for n in names if RULES[n]["kind"] == "voucher"]
    board["vouchers"] = list(dict.fromkeys([*(board.get("vouchers") or []), *vouchers]))

    typed = typed_cards(message)
    if len(typed) < 2:
        return board, None
    in_hand = _places(typed, board.get("hand") or [])
    if in_hand is None:
        board["hand"] = typed
        return board, None
    asked = len(typed) <= 5 and re.search(r"\b(?:play|score|scores|worth|make)\b", message, re.I)
    return board, in_hand if asked and not re.search(r"\b(?:discard|keep|hold|throw|best)", message, re.I) else None


def _in_typed_places(jokers: list[dict], said: str) -> list[dict]:
    """The jokers with any the player put "on the far left" or "rightmost" moved there."""
    names = find_names(said)
    for i, (name, _, end) in enumerate(names):
        stop = names[i + 1][1] if i + 1 < len(names) else len(said)
        side = re.match(r"\s*(?:is |being |sits |placed |goes )?(?:on |at |to |in )?(?:the )?(?:my )?(?:far |very )?(left|right)(most)?\b(?! of| hand)", said[end:stop], re.I)
        if not side:
            continue
        moved = [j for j in jokers if j.get("name") == name]
        rest = [j for j in jokers if j.get("name") != name]
        jokers = moved + rest if side.group(1).lower() == "left" else rest + moved
    return jokers


def _places(typed: list[dict], hand: list[dict]) -> list[int] | None:
    """Where the typed cards are in the hand, or None when any isn't there."""
    free = list(range(len(hand)))
    places = []
    for card in typed:
        at = next((i for i in free if hand[i].get("rank") == card["rank"] and hand[i].get("suit") == card["suit"]), None)
        if at is None:
            return None
        free.remove(at)
        places.append(at)
    return places


def _typed_resources(message: str) -> dict[str, int]:
    found = {}
    for key, pattern in (
        ("money", r"\$\s*(\d{1,4})\b"),
        ("discards", r"\b(\d{1,2}) discards?\b"),
        ("hands", r"\b(\d{1,2}) hands? (?:left|remaining)\b"),
    ):
        if match := re.search(pattern, message, re.I):
            found[key] = int(match.group(1))
    if re.search(r"\b(?:no|zero) (?:more )?discards?\b", message, re.I):
        found["discards"] = 0
    if re.search(r"\b(?:last|final) hand\b", message, re.I):
        found["hands"] = 1
    return found
