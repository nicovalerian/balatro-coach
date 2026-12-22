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
from ..game.details import joker_details
from ..game.rules import RULES, closest
from ..llm.hand_eval import HAND_BASE
from ..llm.reasoning import reasoning_options
from .joker_art import MATCH_MIN, match_jokers, match_shop
from .joker_names import ALL_JOKER_NAMES

logger = logging.getLogger(__name__)

MAX_SIDE = 1568
RANKS = {"2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"}
SUITS = {"Hearts", "Diamonds", "Clubs", "Spades"}
ENHANCEMENTS = {"bonus", "mult", "wild", "glass", "steel", "stone", "gold", "lucky"}
EDITIONS = {"foil", "holographic", "polychrome", "negative"}
SEALS = {"gold", "red", "blue", "purple"}
FOR_SALE = ("joker", "tarot", "planet", "spectral", "voucher", "booster pack")
STICKERS = {"eternal", "perishable", "rental"}

_PROMPT = f"""This is a screenshot of the video game Balatro. List what is visible.

Reply with one JSON object and nothing else:
{{"jokers": [{{"name": str, "edition": str|null, "x": int, "stickers": [str], "debuffed": bool, "text": str|null}}],
 "hand": [{{"rank": str, "suit": str, "enhancement": str|null, "edition": str|null, "seal": str|null, "debuffed": bool}}],
 "played": int, "consumables": [str], "shop": [{{"name": str, "price": int|null, "edition": str|null}}],
 "joker_slots": int|null, "deck_left": int|null, "deck_total": int|null, "hand_type": str|null, "hand_level": int|null,
 "blind": str|null, "boss_effect": str|null, "target": int|null, "round_score": int|null,
 "money": int|null, "hands": int|null, "discards": int|null, "ante": int|null, "round": int|null}}

- jokers: the joker cards the player owns (the top row), left to right, one entry per card. Not the shop's cards.
- name must be copied exactly from this list, or "unknown" if you are not sure:
{", ".join(sorted(ALL_JOKER_NAMES))}
- x: how far the middle of that joker is from the left edge of the screenshot, in percent of its width.
- stickers: round badges on a joker's edge: eternal (pink with an infinity sign), perishable (blue), rental (a yellow coin). Empty for none.
- debuffed: true only when a big red X covers the card.
- text: the words in that joker's description panel, only if the panel is open, with every number exactly as shown. Otherwise null.
- joker_slots: the second number of the counter under the jokers, such as 5 in 4/5.
- hand: the playing cards held along the bottom, left to right. Cards overlap, so count every top-left corner; a counter such as 8/8 under the hand gives the total.
- rank: 2-10, J, Q, K or A. suit: Hearts, Diamonds, Clubs or Spades. With high-contrast colours, Clubs are blue and Diamonds are orange, so go by the shape.
- enhancement, by the card's background (null for a plain white card):
  glass: grey and see-through with wide white diagonal stripes. steel: smooth pale lavender-blue metal over the whole card, clearly not white, with at most a faint sheen.
  gold: golden yellow. lucky: tan, torn, crumpled paper. mult: red and black wavy layers. bonus: blue arrows down the sides.
  wild: several suits mixed on one card. stone: grey rock with no rank or suit.
- edition, a shine over the whole card, picture included: foil (blue tint with bright curved streaks), holographic (pink and orange tint with a fine grid), polychrome (rainbow colours), negative (inverted, dark), or null. seal: gold, red, blue, purple (a wax stamp), or null.
- played: how many cards are out on the table being scored, 0 if none. Don't list them in hand.
- consumables: Tarot, Planet and Spectral cards the player owns (top right). The name is printed at the bottom of the card.
- shop: what is for sale, or the choices in an opened booster pack: jokers (names from the list above), Tarot, Planet and Spectral cards, vouchers, booster packs and playing cards, row by row, left to right.
- deck_left, deck_total: the two numbers under the deck at the bottom right, such as 44/52.
- hand_type, hand_level: the poker hand named above the blue and red boxes and its lvl, null if none is named.
- blind: the name at the top left, such as Small Blind or The Goad, in English even if the game is in another language. boss_effect: the line under it that says what the boss does, or a large message such as "Must play 5 cards". target: "Score at least". ante: the first number of two.
- booster packs: include Jumbo or Mega when the pack says so.
- If a Run Info or Collection window covers the screen, its cards are only examples: leave out every card inside it.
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
    image.load()  # files are read on first use, which two threads at once would break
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
    reading["jokers"] = name_by_art(reading["jokers"], matches)
    if items := (reading.get("shop") or {}).get("items"):
        try:
            kinds = {_for_sale(item) for item in items}
            matches = match_shop(image, jokers="joker" in kinds, voucher="voucher" in kinds)
            reading["shop"] = {"items": name_shop_by_art(items, matches)}
        except Exception as exc:
            logger.warning("Matching shop art failed: %s", exc)
    return reading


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

    jokers = [
        {
            "name": closest(_text(item.get("name")), "joker"),
            "slot": slot,
            "edition": _one_of(item.get("edition"), EDITIONS) or "base",
            "x": _number(item.get("x")),
            "stickers": [s for s in map(_lower, _strings(item.get("stickers"))) if s in STICKERS],
            "debuffed": item.get("debuffed") is True,
            "text": _text(item.get("text"), 300),
        }
        for slot, item in enumerate(_dicts(raw.get("jokers")))
    ]
    _as_fractions(jokers)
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
                "debuffed": item.get("debuffed") is True,
            }
        )
    return {"jokers": jokers, "hand": hand, **_run_details(raw)}


def _run_details(raw: dict) -> dict:
    """Everything but the cards, in the shape the local reader uses, with only what was seen."""

    def numbers(**keys: str) -> dict:
        return {key: n for key, source in keys.items() if (n := _whole(raw.get(source))) is not None}

    blind = {
        **({"name": closest(name, "blind") or name} if (name := _text(raw.get("blind"))) else {}),
        **({"effect": effect} if (effect := _text(raw.get("boss_effect"))) else {}),
        **numbers(target="target"),
    }
    items = [
        {
            "name": closest(name, *FOR_SALE) or name,
            **({"price": price} if (price := _whole(item.get("price"))) is not None else {}),
            **({"edition": edition} if (edition := _one_of(item.get("edition"), EDITIONS)) else {}),
        }
        for item in _dicts(raw.get("shop"))
        if (name := _text(item.get("name")))
    ]
    hand_type = next((h for h in HAND_BASE if h.lower() == _lower(raw.get("hand_type"))), None)
    level = _whole(raw.get("hand_level"))
    details = {
        "score": numbers(current="round_score"),
        "resources": numbers(hands="hands", discards="discards", money="money"),
        "blind": blind,
        "shop": {"items": items} if items else {},
        "consumables": [
            {"name": closest(name, "tarot", "planet", "spectral") or name} for name in _strings(raw.get("consumables"))
        ],
        "hand_levels": {hand_type: level} if hand_type and level else {},
        **numbers(ante="ante", round="round", joker_slots="joker_slots", deck_left="deck_left", deck_total="deck_total"),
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
    return [_joker(name, i, jokers[i], plain=i in plain) for i, name in enumerate(names)]


def name_shop_by_art(items: list[dict], matches: list[dict]) -> list[dict]:
    """The shop's jokers and voucher under the names their art gave. Everything else for sale has
    its name printed on it, so the model's reading stands."""
    items = [dict(item) for item in items]
    for kind in ("joker", "voucher"):
        found = [m for m in matches if RULES[m["name"]]["kind"] == kind]
        listed = [i for i, item in enumerate(items) if _for_sale(item) == kind]
        right = {items[i]["name"] for i in listed} & {m["name"] for m in found}
        if len(found) != len(listed):
            # Which goes with which is only certain for the ones both agree on.
            listed = [i for i in listed if items[i]["name"] not in right]
            found = [m for m in found if m["name"] not in right]
        for i, match in zip(listed, found):
            items[i]["name"] = match["name"]
        items += [{"name": match["name"]} for match in found[len(listed) :]]
    return items


def _for_sale(item: dict) -> str:
    """What an item in the shop is. Unsure readings come back as "unknown" or just "Voucher"."""
    if item["name"] in RULES:
        return RULES[item["name"]]["kind"]
    name = item["name"].lower()
    return "voucher" if "voucher" in name else "joker" if name in ("unknown", "joker") else ""


def _joker(name: str | None, slot: int, read: dict | None = None, plain: bool = False) -> dict:
    """One joker under its final name. plain: its art was seen clearly, so it has no edition."""
    read = read or {}
    return {
        "name": name,
        "slot": slot,
        "edition": "base" if plain else read.get("edition", "base"),
        **{key: read[key] for key in ("stickers", "debuffed") if read.get(key)},
        **(joker_details(name, read["text"], panel=True) if name and read.get("text") else {}),
    }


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


def _text(value: object, limit: int = 120) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _lower(value: object) -> str:
    return _text(value).lower()


def _strings(value: object) -> list[str]:
    return [text for item in value if (text := _text(item))] if isinstance(value, list) else []


def _dicts(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value: object) -> float:
    return max(float(value), 0.0) if isinstance(value, (int, float)) else 0.0


def _as_fractions(jokers: list[dict]) -> None:
    """Turn every x into 0 to 1. Asked for percent, models sometimes answer in thousandths."""
    scale = 1000 if any(joker["x"] > 100 for joker in jokers) else 100
    for joker in jokers:
        joker["x"] = min(joker["x"] / scale, 1.0)


def _one_of(value: object, allowed: set[str]) -> str | None:
    text = str(value or "").strip().lower()
    return text if text in allowed else None
