"""
Names jokers, and the shop's vouchers, by matching their art against pictures of all of them.

Vision models read playing cards well but are poor at naming jokers, and the ones that manage it
cost twenty times more. The art is fixed pixel art, so plain template matching does it better:
look along each row of cards for every picture, at every likely size.

The pictures come from the community wiki through scripts/build_joker_art.py. They are only used
to compare against and are not part of the repository. Without them this returns nothing and the
vision model's own names are used.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .joker_names import ALL_JOKER_NAMES

logger = logging.getLogger(__name__)

ART_PATH = Path(__file__).parent.parent.parent / "data" / "joker_art.npz"

ART_W = 71  # a joker's width in the game's own pixels
PALE = 0.7  # a few jokers are nearly white themselves, so they only need most of their own contrast
TOP_ROW = (0.0, 0.34)  # the jokers a player owns are in the top third of the screen
SHOP_ROW = (0.34, 0.80)  # cards for sale or in an open pack
VOUCHER_BOX = (0.28, 0.56, 0.62, 0.98)  # left, right, top and bottom of the shop's voucher corner
VOUCHER_SCALES = np.arange(1.6, 2.9, 0.06)
VOUCHER_MIN, VOUCHER_LEAD = 0.5, 0.05  # their shimmer lowers the score, but the right one still leads
SCREEN_H = 1080
SCALES = np.arange(1.55, 3.5, 0.15)  # screen pixels per game pixel, on a 1080-line screen
SMALLEST = 1.95  # any smaller and only Wee Joker, drawn at 70% size, can be right
COARSE_W, FINE_W = 24, 60  # template widths: find candidates small, confirm them larger
COARSE_MIN = 0.55
MATCH_MIN = 0.90  # plain cards score 0.91 to 0.99; the best wrong match seen was 0.88
SHINY_MIN = 0.85  # foil and holographic cards score lower, so these must also stand clear (below)
FLAT = 25  # a patch with less contrast than this is empty table, not a card
VISIBLE = 0.72  # the share of a card still showing when the next one overlaps it


def match_jokers(image: Image.Image) -> list[dict]:
    """[{"name", "x", "score"}] for each owned joker recognised, left to right. x is the card's middle, 0 to 1."""
    return _match(_frame(image), TOP_ROW, {n: t for n, t in _templates().items() if n in ALL_JOKER_NAMES})


def match_shop(image: Image.Image, jokers: bool = True, voucher: bool = True) -> list[dict]:
    """The same for the jokers and the voucher for sale; skip either when the shop has none.
    Jokers must match closely: a shop has a lot else in it."""
    frame, templates = _frame(image), _templates()
    found = []
    if jokers:
        matches = _match(frame, SHOP_ROW, {n: t for n, t in templates.items() if n in ALL_JOKER_NAMES})
        found += [match for match in matches if match["score"] >= MATCH_MIN]
    if voucher and (best := _match_voucher(frame, {n: t for n, t in templates.items() if n not in ALL_JOKER_NAMES})):
        found.append(best)
    return found


def _match_voucher(frame: np.ndarray, templates: dict) -> dict | None:
    height, width = frame.shape[:2]
    left, right, top, bottom = VOUCHER_BOX
    box = frame[int(top * height) : int(bottom * height), int(left * width) : int(right * width)]
    best: dict[str, tuple[float, float]] = {}
    for scale in VOUCHER_SCALES:
        shrink = FINE_W / (ART_W * scale * height / SCREEN_H)
        small = _shrink(box, shrink)
        for name, sizes in templates.items():
            template = sizes[FINE_W]
            if small.shape[0] < template.shape[0] or small.shape[1] < template.shape[1]:
                continue
            _, score, _, (x, _) = cv2.minMaxLoc(cv2.matchTemplate(small, template, cv2.TM_CCOEFF_NORMED))
            if score > best.get(name, (0.0, 0.0))[0]:
                best[name] = (score, left + (x + FINE_W / 2) / shrink / width)
    ranked = sorted(best.items(), key=lambda item: -item[1][0])
    if len(ranked) < 2:
        return None
    (name, (score, x)), (_, (second, _)) = ranked[:2]
    clear = score >= VOUCHER_MIN and score - second >= VOUCHER_LEAD
    return {"name": name, "x": x, "score": score} if clear else None


def _frame(image: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)


def _match(frame: np.ndarray, band: tuple[float, float], templates: dict) -> list[dict]:
    if not templates:
        return []
    height, width = frame.shape[:2]
    row = frame[int(height * band[0]) : int(height * band[1])]
    coarse = _candidates(row, height, templates)
    found = [match for c in coarse if (match := _confirm(row, height, width, templates, *c))]
    smallest = ART_W * SMALLEST * height / SCREEN_H / width
    cards = _best_per_card([m for m in found if m["width"] >= smallest or m["name"] == "Wee Joker"])
    return [{"name": _joker_or_wee(m, cards, smallest), "x": m["x"], "score": m["score"]} for m in cards]


def _joker_or_wee(match: dict, cards: list[dict], smallest: float) -> str:
    """Joker and Wee Joker are the same picture, so only the size next to the other jokers tells them apart."""
    if match["name"] not in ("Joker", "Wee Joker"):
        return match["name"]
    others = [m["width"] for m in cards if m["name"] not in ("Joker", "Wee Joker")]
    usual = 0.85 * max(others) if others else smallest
    return "Wee Joker" if match["width"] < usual else "Joker"


def _candidates(row: np.ndarray, height: int, templates: dict) -> list[tuple[str, float, float]]:
    """(name, scale, left edge in pixels) worth a closer look."""
    out: list[tuple[float, str, float, float]] = []
    for scale in SCALES:
        shrink = COARSE_W / (ART_W * scale * height / SCREEN_H)
        small = _shrink(row, shrink)
        for name, sizes in templates.items():
            if scale < SMALLEST - 0.1 and name != "Wee Joker":
                continue
            template = sizes[COARSE_W]
            if small.shape[0] < template.shape[0] or small.shape[1] < template.shape[1]:
                continue
            best = cv2.matchTemplate(small, template, cv2.TM_CCOEFF_NORMED).max(axis=0)
            for _ in range(5):  # the same joker can be there more than once
                x = int(best.argmax())
                if best[x] < COARSE_MIN:
                    break
                out.append((float(best[x]), name, float(scale), x / shrink))
                best[max(0, x - COARSE_W // 2) : x + COARSE_W // 2] = -1

    # Keep the strongest few at each place, whatever their size.
    out.sort(reverse=True)
    card = ART_W * 2.5 * height / SCREEN_H
    kept: list[tuple[str, float, float]] = []
    for _, name, scale, x in out:
        near = [k for k in kept if abs(k[2] - x) < card * 0.3]
        if len(near) < 8 and sum(k[0] == name for k in near) < 2:
            kept.append((name, scale, x))
    return kept


def _confirm(row, height, width, templates, name: str, scale: float, left: float) -> dict | None:
    template = templates[name][FINE_W]
    best = None
    for s in (scale - 0.08, scale, scale + 0.08):
        shrink = FINE_W / (ART_W * s * height / SCREEN_H)
        pad = 0.15 * FINE_W / shrink
        x0 = max(0, int(left - pad))
        window = _shrink(row[:, x0 : int(left + FINE_W / shrink + 2 * pad)], shrink)
        if window.shape[0] < template.shape[0] or window.shape[1] < template.shape[1]:
            continue
        scores = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, _) = cv2.minMaxLoc(scores)
        if best is None or score > best["score"]:
            y = scores.max(axis=1).argmax()
            patch = window[y : y + template.shape[0], x : x + template.shape[1]]
            best = {"contrast": float(patch.std()), "width": ART_W * s * height / SCREEN_H / width, "name": name, "x": (x0 + (x + FINE_W / 2) / shrink) / width, "score": float(score)}
    return best if best and best["score"] >= SHINY_MIN and best["contrast"] >= min(FLAT, PALE * float(template.std())) else None


def _best_per_card(found: list[dict]) -> list[dict]:
    """The best match at each place. A weaker one counts only a full card away from the rest,
    because the gap between two cards can look a little like some jokers."""
    kept: list[dict] = []
    for match in sorted(found, key=lambda m: -m["score"]):
        room = match["width"] * (0.5 if match["score"] >= MATCH_MIN else 0.95)
        if all(abs(match["x"] - other["x"]) > room for other in kept):
            kept.append(match)
    return sorted(kept, key=lambda m: m["x"])


def _shrink(image: np.ndarray, factor: float) -> np.ndarray:
    size = (max(1, round(image.shape[1] * factor)), max(1, round(image.shape[0] * factor)))
    return cv2.GaussianBlur(cv2.resize(image, size, interpolation=cv2.INTER_AREA), (3, 3), 0.7)


@lru_cache(maxsize=1)
def _templates() -> dict[str, dict[int, np.ndarray]]:
    if not ART_PATH.exists():
        logger.warning("%s not found, so jokers are named by the vision model. Run scripts/build_joker_art.py.", ART_PATH)
        return {}
    out: dict[str, dict[int, np.ndarray]] = {}
    for name, art in np.load(ART_PATH, allow_pickle=False).items():
        sizes = {}
        for w in (COARSE_W, FINE_W):
            small = _shrink(art, w / art.shape[1])
            edge = max(1, round(w * 0.06))
            sizes[w] = small[edge:-edge, edge : round(w * VISIBLE)]
        out[name] = sizes
    return out
