"""
Reads a screenshot with a vision model: cards, jokers, blind, money, shop and the rest of the run.

Jokers whose art was recognised (joker_art.py) keep that name; the model fills in the rest.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from openai import OpenAI
from PIL import Image

from ..config import settings
from ..llm.reasoning import reasoning_options
from .joker_art import MATCH_MIN, match_jokers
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
{{"jokers": [{{"name": str, "edition": str|null, "x": int}}],
 "hand": [{{"rank": str, "suit": str, "enhancement": str|null, "edition": str|null, "seal": str|null}}],
 "played": int, "consumables": [str], "shop": [{{"name": str, "price": int|null}}],
 "blind": str|null, "boss_effect": str|null, "target": int|null, "round_score": int|null,
 "money": int|null, "hands": int|null, "discards": int|null, "ante": int|null, "round": int|null}}

- jokers: the joker cards the player owns (the top row), left to right, one entry per card. Not the shop's cards.
- name must be copied exactly from this list, or "unknown" if you are not sure:
{", ".join(sorted(ALL_JOKER_NAMES))}
- x: how far the middle of that joker is from the left edge of the screenshot, in percent of its width.
- hand: the playing cards held along the bottom, left to right. Cards overlap, so count every top-left corner; a counter such as 8/8 under the hand gives the total.
- rank: 2-10, J, Q, K or A. suit: Hearts, Diamonds, Clubs or Spades. With high-contrast colours, Clubs are blue and Diamonds are orange, so go by the shape.
- enhancement, by the card's background (null for a plain white card):
  glass: grey and see-through with wide white diagonal stripes. steel: smooth pale blue-grey metal, no stripes.
  gold: golden yellow. lucky: tan, torn, crumpled paper. mult: red and black wavy layers. bonus: blue arrows down the sides.
  wild: several suits mixed on one card. stone: grey rock with no rank or suit.
- edition: foil, holographic, polychrome, negative, or null. seal: gold, red, blue, purple (a wax stamp), or null.
- played: how many cards are out on the table being scored, 0 if none. Don't list them in hand.
- consumables: Tarot, Planet and Spectral cards the player owns (top right), by name.
- shop: what is for sale, or the choices in an opened booster pack, by name.
- blind: the name at the top left, such as Small Blind or The Goad. boss_effect: the line under it that says what the boss does, or a large message such as "Must play 5 cards". target: "Score at least". ante: the first number of two.
- Read numbers from the panel on the left. Use null for any you can't see, and an empty list for anything that isn't on screen."""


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
            extra_body=reasoning_options(model, vision=True),
        )
        return parse_reading(reply.choices[0].message.content or "")
    except Exception as exc:  # the coach still has the local reading
        logger.warning("Vision reading with '%s' failed: %s", model, exc)
        return None


def read_screenshot(client: OpenAI, models: list[str], image: Image.Image) -> dict | None:
    """Cards and jokers from the first model that sees any, with jokers named by their art."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        art = pool.submit(match_jokers, image)
        reading = None
        for model in models:
            reading = read_cards(client, model, image)
            if reading and any(reading.values()):
                break
        try:
            matches = art.result()
        except Exception as exc:  # a picture this odd is still readable by the model
            logger.warning("Matching joker art failed: %s", exc)
            matches = []
    if not reading and not matches:
        return None
    reading = reading or {"jokers": [], "hand": []}
    return {**reading, "jokers": name_by_art(reading["jokers"], matches)}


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
            "x": _fraction(item.get("x")),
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
    return {"jokers": jokers, "hand": hand, **_run_details(raw)}


def _run_details(raw: dict) -> dict:
    """Everything but the cards, in the shape the local reader uses, with only what was seen."""

    def numbers(**keys: str) -> dict:
        return {key: n for key, source in keys.items() if (n := _whole(raw.get(source))) is not None}

    blind = {
        **{key: text for key, source in (("name", "blind"), ("effect", "boss_effect")) if (text := _text(raw.get(source)))},
        **numbers(target="target"),
    }
    items = [
        {"name": name, **({"price": price} if (price := _whole(item.get("price"))) is not None else {})}
        for item in _dicts(raw.get("shop"))
        if (name := _text(item.get("name")))
    ]
    owned = raw.get("consumables")
    details = {
        "score": numbers(current="round_score"),
        "resources": numbers(hands="hands", discards="discards", money="money"),
        "blind": blind,
        "shop": {"items": items} if items else {},
        "consumables": [{"name": name} for c in (owned if isinstance(owned, list) else []) if (name := _text(c))],
        **numbers(ante="ante", round="round"),
    }
    return {key: value for key, value in details.items() if value not in ({}, [])}


def name_by_art(jokers: list[dict], matches: list[dict]) -> list[dict]:
    """The model's jokers with the names their art gave, which are far more reliable.

    Both lists run left to right. When the counts agree they pair up in order. When the model saw
    more cards, each match goes to the entry nearest its place on screen; when it saw fewer, the
    unsure matches go first, since models count cards well.
    """
    spare = len(matches) - len(jokers)
    unsure = sorted((m for m in matches if m["score"] < MATCH_MIN), key=lambda m: m["score"])
    if spare > 0:
        matches = [m for m in matches if m not in unsure[:spare]]
    if not matches or not jokers:
        return [_joker(m["name"], i) for i, m in enumerate(matches)] or [_joker(j["name"], i, j) for i, j in enumerate(jokers)]
    if len(jokers) < len(matches):
        return [_joker(m["name"], i) for i, m in enumerate(matches)]
    names = [joker["name"] for joker in jokers]
    slots = min(
        combinations(range(len(jokers)), len(matches)),
        key=lambda pick: sum(
            abs(jokers[i]["x"] - m["x"]) - 0.05 * (names[i] == m["name"]) for i, m in zip(pick, matches)
        ),
    )
    for i, match in zip(slots, matches):
        names[i] = match["name"]
    # A close match means nothing covers the art, so any edition the model saw there is a mistake.
    plain = {i for i, m in zip(slots, matches) if m["score"] >= MATCH_MIN}
    return [_joker(name, i, None if i in plain else jokers[i]) for i, name in enumerate(names)]


def _joker(name: str | None, slot: int, read: dict | None = None) -> dict:
    return {"name": name, "slot": slot, "edition": (read or {}).get("edition", "base")}


def state_from_reading(reading: dict) -> dict:
    """The reading in the shape the local reader uses, so the rest of the app can't tell them apart."""
    seen = {key: value for key, value in reading.items() if key not in ("hand", "jokers")}
    return {
        "screen_type": "shop" if "shop" in seen else "hand" if reading["hand"] else "unknown",
        "confidence": 1.0,
        "low_confidence": False,
        "hand": reading["hand"],
        "jokers": [
            {**joker, "name": joker["name"] or f"Joker {slot + 1} (unidentified)"}
            for slot, joker in enumerate(reading["jokers"])
        ],
        "consumables": [],
        "score": {},
        "resources": {},
        "blind": {},
        "ante": None,
        "round": None,
        "shop": {},
        **seen,
    }


def _whole(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.replace(",", "").replace("$", "").strip()
        return int(value) if value.isdigit() else None
    return int(value) if isinstance(value, (int, float)) and value >= 0 else None


def _text(value: object) -> str:
    return " ".join(str(value).split())[:120] if isinstance(value, str) else ""


def _dicts(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _fraction(percent: object) -> float:
    return min(max(float(percent), 0.0), 100.0) / 100 if isinstance(percent, (int, float)) else 0.0


def _one_of(value: object, allowed: set[str]) -> str | None:
    text = str(value or "").strip().lower()
    return text if text in allowed else None
