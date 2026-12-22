"""
Names the player's jokers by matching their art against pictures of all 150.

Vision models read playing cards well but are poor at naming jokers, and the ones that manage it
cost twenty times more. The art is fixed pixel art, so plain template matching does it better:
look along the top row for each joker's picture, at every likely size.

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

logger = logging.getLogger(__name__)

ART_PATH = Path(__file__).parent.parent.parent / "data" / "joker_art.npz"

ART_W = 71  # a joker's width in the game's own pixels
TOP_ROW = 0.34  # the jokers a player owns are in the top third of the screen
SCREEN_H = 1080
SCALES = np.arange(1.75, 3.5, 0.15)  # screen pixels per game pixel, on a 1080-line screen
COARSE_W, FINE_W = 24, 60  # template widths: find candidates small, confirm them larger
COARSE_MIN = 0.55
MATCH_MIN = 0.90  # plain cards score 0.91 to 0.99; the best wrong match seen was 0.88
SHINY_MIN = 0.85  # foil and holographic cards score lower, so these must also stand clear (below)
FLAT = 25  # a patch with less contrast than this is empty table, not a card
VISIBLE = 0.72  # the share of a card still showing when the next one overlaps it


def match_jokers(image: Image.Image) -> list[dict]:
    """[{"name", "x", "score"}] for each joker recognised, left to right. x is the card's middle, 0 to 1."""
    templates = _templates()
    if not templates:
        return []
    frame = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    height, width = frame.shape[:2]
    row = frame[: int(height * TOP_ROW)]
    coarse = _candidates(row, height, templates)
    found = [match for c in coarse if (match := _confirm(row, height, width, templates, *c))]
    return _best_per_card(found)


def _candidates(row: np.ndarray, height: int, templates: dict) -> list[tuple[str, float, float]]:
    """(name, scale, left edge in pixels) worth a closer look."""
    out: list[tuple[float, str, float, float]] = []
    for scale in SCALES:
        shrink = COARSE_W / (ART_W * scale * height / SCREEN_H)
        small = _shrink(row, shrink)
        for name, sizes in templates.items():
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
    return best if best and best["score"] >= SHINY_MIN and best["contrast"] >= FLAT else None


def _best_per_card(found: list[dict]) -> list[dict]:
    """The best match at each place. A weaker one counts only a full card away from the rest,
    because the gap between two cards can look a little like some jokers."""
    kept: list[dict] = []
    for match in sorted(found, key=lambda m: -m["score"]):
        room = match["width"] * (0.5 if match["score"] >= MATCH_MIN else 0.95)
        if all(abs(match["x"] - other["x"]) > room for other in kept):
            kept.append(match)
    return [{key: m[key] for key in ("name", "x", "score")} for m in sorted(kept, key=lambda m: m["x"])]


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
