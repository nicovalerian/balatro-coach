"""
What everything in Balatro does, looked up by name.

rules.json holds one line for each of the 150 jokers, every consumable, voucher, tag, blind, deck,
stake, booster pack and card modifier (scripts/build_rules.py). Whatever is on screen or named in
the question gets its line, so the coach never has to rely on memory for what a card does.
"""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from pathlib import Path

RULES: dict[str, dict] = json.loads((Path(__file__).parent / "rules.json").read_text(encoding="utf-8"))
MAX_RULES = 40

# Everyday words, matched only when written as the game writes them.
_CAPITALS_ONLY = {
    "Joker", "Blank", "Death", "Strength", "Justice", "Earth", "Medium", "Familiar", "Grim", "Hone", "Aura",
    "Illusion", "The Order", "The House", "The Club", "The Mark", "The World", "Small Blind", "Big Blind",
}
_OTHER_NAMES = {
    "Caino": "Canio", "Oops All Sixes": "Oops! All 6s", "Chad": "Hanging Chad", "Idol": "The Idol",
    "Holo": "Holographic", "Poly": "Polychrome", "Triblet": "Triboulet", "Wheel of Fortune": "The Wheel of Fortune",
    "Blue Print": "Blueprint", "Brain Storm": "Brainstorm", "Hermit": "The Hermit", "Fool": "The Fool", "Magician": "The Magician",
}
# "a steel king", "glass cards"
_ENHANCED = re.compile(
    r"\b(bonus|mult|wild|glass|steel|stone|gold|lucky)\s+(?:cards?|aces?|kings?|queens?|jacks?|10s?|[2-9]s?|[AKQJ])\b", re.I
)
# Questions about a whole group, such as "which jokers give X Mult", need the whole group.
_GROUPS = {
    "joker": r"jokers?", "tarot": r"tarots?(?: cards?)?", "planet": r"planets?(?: cards?)?",
    "spectral": r"spectrals?(?: cards?)?", "voucher": r"vouchers?", "tag": r"(?:skip )?tags?",
    "blind": r"boss(?:es)?(?: blinds?)?", "deck": r"decks?", "stake": r"stakes?", "sticker": r"stickers?",
    "seal": r"seals?", "edition": r"editions?", "enhancement": r"enhancements?", "booster pack": r"(?:booster )?packs?",
}
_ASKS_FOR_ALL = r"\b(?:which|what|any|all|every|each|list|best|worst|good|strongest|other)\s+(?:\w+\s+){0,3}?"


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _pattern(name: str) -> str:
    """The name with punctuation, accents, spaces and a plural s all optional."""
    words = re.findall(r"[^\W_]+", name.replace("'", ""))
    body = r"[\s\-!.]*".join(r"'?".join("[eé]" if c in "eé" else re.escape(c) for c in w) for w in words)
    return rf"(?<!\w){body}(?:s|es)?(?!\w)"


_NAMES = {**{name: name for name in RULES}, **_OTHER_NAMES}
_BY_PLAIN = {_plain(name): real for name, real in _NAMES.items()}
_LONGEST_FIRST = sorted(_NAMES, key=len, reverse=True)
_FINDERS = [
    (re.compile("|".join(_pattern(n) for n in _LONGEST_FIRST if n not in _CAPITALS_ONLY), re.I)),
    (re.compile("|".join(_pattern(n) for n in _LONGEST_FIRST if n in _CAPITALS_ONLY and n != "Joker"))),
    # The joker called Joker, told apart from the word: "Joker (+4 Mult)", "Joker, Cavendish", "my jokers: Joker"
    (re.compile(r"(?<=[:,]\s)Joker(?=\s*(?:[,.)]|and\b|then\b|$))|(?<!\w)Joker(?=\s*(?:\(|\+4|then\b))")),
]


def find_names(text: str) -> list[tuple[str, int, int]]:
    """Every game item named in the text as (name, start, end), in the order they appear."""
    taken: list[tuple[str, int, int]] = []
    for finder in _FINDERS:
        for match in finder.finditer(text):
            start, end = match.span()
            if all(end <= s or start >= e for _, s, e in taken):
                word = _plain(match.group())
                name = _BY_PLAIN.get(word) or _BY_PLAIN.get(word.removesuffix("s")) or _BY_PLAIN.get(word.removesuffix("es"))
                if name:
                    taken.append((name, start, end))
    for match in _ENHANCED.finditer(text):
        start, end = match.span()
        if all(end <= s or start >= e for _, s, e in taken):
            taken.append((f"{match.group(1).capitalize()} Card", start, end))
    return sorted(taken, key=lambda t: t[1])


def closest(name: str, *kinds: str) -> str | None:
    """The real name for one read off a screenshot, or None when nothing is close."""
    pool = {_plain(n): real for n, real in _NAMES.items() if not kinds or RULES[real]["kind"] in kinds}
    wanted = _plain(name)
    if wanted in pool:
        return pool[wanted]
    # "Standard Mega Pack" for Mega Standard Pack
    for n, real in _NAMES.items():
        if sorted(name.lower().split()) == sorted(n.lower().split()) and RULES[real]["kind"] in (kinds or [RULES[real]["kind"]]):
            return real
    # Consumables print a shortened name: "Lovers", "Wheel of Fortune"
    if f"the{wanted}" in pool:
        return pool[f"the{wanted}"]
    near = difflib.get_close_matches(wanted, pool, n=1, cutoff=0.82)
    return pool[near[0]] if near else None


def line(name: str) -> str:
    rule = RULES[name]
    facts = [rule.get("rarity"), rule["kind"], f"${rule['cost']}" if "cost" in rule else None]
    return f"{name} ({', '.join(f for f in facts if f)}): {rule['text']}"


def names_on_screen(state: dict | None) -> list[str]:
    """Everything with a rule in a game state read from a screenshot."""
    state = state or {}
    names = [j.get("name") for j in state.get("jokers") or []]
    names += [c.get("name") for c in state.get("consumables") or []]
    names += [i.get("name") for i in (state.get("shop") or {}).get("items") or []]
    names += [(state.get("blind") or {}).get("name"), state.get("deck"), *(state.get("vouchers") or []), *(state.get("tags") or [])]
    for card in [*(state.get("jokers") or []), *(state.get("hand") or []), *((state.get("shop") or {}).get("items") or [])]:
        names += [
            f"{card['enhancement'].capitalize()} Card" if card.get("enhancement") else None,
            f"{card['seal'].capitalize()} Seal" if card.get("seal") else None,
            str(card.get("edition") or "").capitalize(),
            *(str(s).capitalize() for s in card.get("stickers") or []),
        ]
    return [name for name in dict.fromkeys(names) if name in RULES]


def rules_for(message: str, states: list[dict | None]) -> str:
    """The lines the coach needs for this question."""
    # What a Blueprint, say, is worth depends on the board, so the board always comes along.
    asked = [name for name, _, _ in find_names(message)]
    seen = [name for state in states for name in names_on_screen(state)]
    names = list(dict.fromkeys(asked + seen))[:MAX_RULES]
    parts = []
    for kind, words in _GROUPS.items():
        if re.search(rf"{_ASKS_FOR_ALL}{words}\b", message, re.I):
            members = [name for name, rule in RULES.items() if rule["kind"] == kind]
            parts.append(f"Every {kind} in the game:\n" + "\n".join(f"- {line(name)}" for name in members))
            names = [name for name in names if name not in members]
    if names:
        parts.insert(0, "What each one here does:\n" + "\n".join(f"- {line(name)}" for name in names))
    return "\n\n".join(parts)
