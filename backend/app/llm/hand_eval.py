"""Poker hand values by level, and levels typed in a message."""
from __future__ import annotations

import re

RANK_TO_STRAIGHT_VALUE = {
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7": 7,
    "8": 8,
    "9": 9,
    "10": 10,
    "J": 11,
    "Q": 12,
    "K": 13,
    "A": 14,
}

RANK_TO_CHIPS = {
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7": 7,
    "8": 8,
    "9": 9,
    "10": 10,
    "J": 10,
    "Q": 10,
    "K": 10,
    "A": 11,
}

# Weakest first
HAND_BASE = {
    "High Card": (5, 1),
    "Pair": (10, 2),
    "Two Pair": (20, 2),
    "Three of a Kind": (30, 3),
    "Straight": (30, 4),
    "Flush": (35, 4),
    "Full House": (40, 4),
    "Four of a Kind": (60, 7),
    "Straight Flush": (100, 8),
    "Royal Flush": (100, 8),
    "Five of a Kind": (120, 12),
    "Flush House": (140, 14),
    "Flush Five": (160, 16),
}

# chips_per_level, mult_per_level, from the wiki's Planet Cards table
HAND_LEVEL_SCALING: dict[str, tuple[int, int]] = {
    "High Card":        (10, 1),
    "Pair":             (15, 1),
    "Two Pair":         (20, 1),
    "Three of a Kind":  (20, 2),
    "Straight":         (30, 3),
    "Flush":            (15, 2),
    "Full House":       (25, 2),
    "Four of a Kind":   (30, 3),
    "Straight Flush":   (40, 4),
    "Royal Flush":      (40, 4),
    "Five of a Kind":   (35, 3),
    "Flush House":      (40, 4),
    "Flush Five":       (50, 3),
}


def compute_hand_stats(name: str, level: int) -> tuple[int, int]:
    """Return (chips, mult) for the given hand at the given level (1-based)."""
    base_chips, base_mult = HAND_BASE[name]
    chips_per_lvl, mult_per_lvl = HAND_LEVEL_SCALING.get(name, (0, 0))
    bonus = max(0, level - 1)
    return base_chips + bonus * chips_per_lvl, base_mult + bonus * mult_per_lvl


_HAND_NAMES = "|".join(sorted(HAND_BASE, key=len, reverse=True))

_LEVEL_RE = [
    re.compile(rf"\b(?:level|lvl|lv)\.?\s*(\d{{1,3}})\s+({_HAND_NAMES})\b", re.IGNORECASE),
    re.compile(rf"\b({_HAND_NAMES})s?\s*(?:is|are|at|\(|:|,)?\s*(?:at\s+)?(?:level|lvl|lv)\.?\s*(\d{{1,3}})\b", re.IGNORECASE),
]


def parse_levels_from_text(text: str) -> dict[str, int]:
    """Hand levels the player typed, such as "level 3 Full House" or "Flush is lvl 5"."""
    canonical = {name.lower(): name for name in HAND_BASE}
    levels: dict[str, int] = {}
    for pattern in _LEVEL_RE:
        for first, second in pattern.findall(text):
            level, name = (first, second) if first.isdigit() else (second, first)
            if int(level) >= 1:
                levels.setdefault(canonical[name.lower()], int(level))
    return levels
