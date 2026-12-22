"""
Reads the cards and jokers in a screenshot with a vision model.

The local detector is dependable for numbers (money, hands, ante, blind) but misses overlapping
cards and can't name most jokers, so its numbers are kept and its cards and jokers are replaced.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import re

from openai import OpenAI
from PIL import Image

from ..config import settings
from ..llm.reasoning import reasoning_options
from .joker_names import ALL_JOKER_NAMES

logger = logging.getLogger(__name__)

MAX_SIDE = 1568
RANKS = {"2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"}
SUITS = {"Hearts", "Diamonds", "Clubs", "Spades"}
ENHANCEMENTS = {"bonus", "mult", "wild", "glass", "steel", "stone", "gold", "lucky"}
EDITIONS = {"foil", "holographic", "polychrome", "negative"}
SEALS = {"gold", "red", "blue", "purple"}

_PROMPT = f"""This is a screenshot of the video game Balatro. List what is visible.

Reply with one JSON object and nothing else:
{{"jokers": [{{"name": str, "edition": str|null}}],
 "hand": [{{"rank": str, "suit": str, "enhancement": str|null, "edition": str|null, "seal": str|null}}]}}

- jokers: the joker cards the player owns (the top row), left to right, one entry per card. Not the shop's cards.
- name must be copied exactly from this list, or "unknown" if you are not sure:
{", ".join(sorted(ALL_JOKER_NAMES))}
- hand: the playing cards held along the bottom, left to right. Cards overlap, so count every top-left corner; a counter such as 8/8 under the hand gives the total.
- rank: 2-10, J, Q, K or A. suit: Hearts, Diamonds, Clubs or Spades. With high-contrast colours, Clubs are blue and Diamonds are orange, so go by the shape.
- enhancement: bonus, mult, wild, glass (pale, tinted, see-through), steel (grey metal with diagonal streaks), stone, gold (shiny gold metal), lucky, or null.
- edition: foil, holographic, polychrome, negative, or null. seal: gold, red, blue, purple (a wax stamp), or null.
- Use an empty list for anything that isn't on screen."""


def read_cards(client: OpenAI, model: str, image: Image.Image) -> dict | None:
    """Return {"jokers": [...], "hand": [...]}, or None if the model gave nothing usable."""
    try:
        reply = client.chat.completions.create(
            model=model,
            max_completion_tokens=2500,
            temperature=0,
            timeout=settings.vision_timeout,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": to_data_url(image)}},
                        {"type": "text", "text": _PROMPT},
                    ],
                }
            ],
            extra_body=reasoning_options(model),
        )
        return parse_reading(reply.choices[0].message.content or "")
    except Exception as exc:  # the coach still has the local reading
        logger.warning("Vision reading with '%s' failed: %s", model, exc)
        return None


def read_with_fallbacks(client: OpenAI, models: list[str], image: Image.Image) -> dict | None:
    """The first model's reading that has any cards or jokers in it."""
    for model in models:
        reading = read_cards(client, model, image)
        if reading and (reading["hand"] or reading["jokers"]):
            return reading
    return None


def to_data_url(image: Image.Image) -> str:
    """JPEG at most MAX_SIDE wide, whatever format was uploaded."""
    copy = image.convert("RGB")
    copy.thumbnail((MAX_SIDE, MAX_SIDE))
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.standard_b64encode(buffer.getvalue()).decode()


def parse_reading(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        raw = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict):
        return None

    known = {name.lower(): name for name in ALL_JOKER_NAMES}
    jokers = [
        {
            "name": known.get(str(item.get("name", "")).strip().lower()),
            "slot": slot,
            "edition": _one_of(item.get("edition"), EDITIONS) or "base",
        }
        for slot, item in enumerate(_dicts(raw.get("jokers")))
    ]
    hand = []
    for item in _dicts(raw.get("hand")):
        rank = str(item.get("rank", "")).strip().upper()
        suit = str(item.get("suit", "")).strip().capitalize()
        enhancement = _one_of(item.get("enhancement"), ENHANCEMENTS)
        if enhancement != "stone" and (rank not in RANKS or suit not in SUITS):
            continue
        hand.append(
            {
                "rank": rank if rank in RANKS else None,
                "suit": suit if suit in SUITS else None,
                "enhanced": enhancement is not None,
                "enhancement": enhancement,
                "edition": _one_of(item.get("edition"), EDITIONS) or "base",
                "seal": _one_of(item.get("seal"), SEALS),
            }
        )
    return {"jokers": jokers, "hand": hand}


def merge_reading(state: dict, reading: dict | None) -> dict:
    """The local reading with the model's cards and jokers, where it saw at least as many."""
    if not reading:
        return state
    merged = dict(state)
    local_jokers = state.get("jokers") or []
    if len(reading["jokers"]) >= len(local_jokers) and reading["jokers"]:
        merged["jokers"] = [
            {**joker, "name": joker["name"] or _local_name(local_jokers, slot) or f"Joker {slot + 1} (unidentified)"}
            for slot, joker in enumerate(reading["jokers"])
        ]
    if len(reading["hand"]) >= len(state.get("hand") or []) and reading["hand"]:
        merged["hand"] = reading["hand"]
    return merged


def _local_name(jokers: list[dict], slot: int) -> str | None:
    return jokers[slot].get("name") if slot < len(jokers) else None


def _dicts(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _one_of(value: object, allowed: set[str]) -> str | None:
    text = str(value or "").strip().lower()
    return text if text in allowed else None
