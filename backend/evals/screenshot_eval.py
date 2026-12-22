"""
How accurately screenshots are read, against labels made by hand (screenshots.json).

    python evals/screenshot_eval.py [runs per screenshot]

The pictures are Steam's and the Balatro wiki's, so they are downloaded here and not kept in the
repository. A joker labelled null isn't scored: its picture was replaced in a later version of the
game, or can't be told by eye. To add your own, put its path under "file" and label what you see.
"""
from __future__ import annotations

import io
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402
from openai import OpenAI  # noqa: E402
from PIL import Image  # noqa: E402

from app.config import settings  # noqa: E402
from app.cv import vision_read  # noqa: E402

SUITS = {"S": "Spades", "H": "Hearts", "D": "Diamonds", "C": "Clubs"}
EDITIONS = {"foil", "holographic", "polychrome", "negative"}
NUMBERS = {
    "target": ("blind", "target"), "score": ("score", "current"), "hands": ("resources", "hands"),
    "discards": ("resources", "discards"), "money": ("resources", "money"), "ante": ("ante",), "round": ("round",),
}


def load(label: dict) -> Image.Image:
    if "file" in label:
        return Image.open(ROOT / label["file"]).convert("RGB")
    reply = requests.get(label["url"], headers={"User-Agent": "Mozilla/5.0 (compatible; eval/1.0)"}, timeout=30)
    reply.raise_for_status()
    return Image.open(io.BytesIO(reply.content)).convert("RGB")


def cards(text: str) -> list[dict]:
    """"AS glass, 9C debuffed" as the cards it names. A "?" means what is on the card can't be told by eye."""
    out = []
    for item in filter(None, (part.strip() for part in text.split(","))):
        name, *marks = item.split()
        seal = next((m.removesuffix("-seal") for m in marks if m.endswith("-seal")), None)
        edition = next((m for m in marks if m in EDITIONS), "base")
        rest = [m for m in marks if m not in EDITIONS and not m.endswith("-seal") and m not in ("debuffed", "?")]
        out.append({"rank": name[:-1], "suit": SUITS[name[-1]], "enhancement": rest[0] if rest else None,
                    "edition": edition, "seal": seal, "debuffed": "debuffed" in marks, "unsure": "?" in marks})
    return out


def pairs(want: list, got: list) -> list[tuple]:
    """Lines the two lists up, so that one missed card doesn't make every later one wrong."""
    out = []
    for kind, a, b, c, d in SequenceMatcher(None, want, got, autojunk=False).get_opcodes():
        out += [(i, c + i - a if kind == "equal" or c + i - a < d else None) for i in range(a, b)]
    return out


def grade(label: dict, state: dict | None) -> dict[str, list[tuple[bool, str]]]:
    state = state or {}
    out: dict[str, list[tuple[bool, str]]] = defaultdict(list)

    def check(field: str, want, got) -> None:
        out[field].append((want == got, f"{label['id']}: {field}: should be {want}, read {got}"))

    want, got = cards(label["hand"]), state.get("hand") or []
    names = [f"{c['rank']} of {c['suit']}" for c in want]
    read = [f"{c.get('rank')} of {c.get('suit')}" for c in got]
    for i, j in pairs(names, read):
        check("playing cards (rank and suit)", names[i], read[j] if j is not None else None)
        if j is not None and not want[i]["unsure"]:
            marks = [{k: c.get(k) or None for k in ("enhancement", "seal", "debuffed")} | {"edition": c.get("edition") or "base"} for c in (want[i], got[j])]
            special = marks[0] != {"enhancement": None, "seal": None, "debuffed": None, "edition": "base"}
            check("what is on special cards" if special else "plain cards read as plain", marks[0], marks[1])
    check("number of cards in hand", len(want), len(got))

    jokers = [j["name"] for j in state.get("jokers") or []]
    check("number of jokers", len(label["jokers"]), len(jokers))
    for i, joker in enumerate(label["jokers"]):
        if joker:
            check("joker names", joker["name"], jokers[i] if i < len(jokers) else None)
            check("joker editions", joker["edition"], state["jokers"][i].get("edition") if i < len(jokers) else None)
    if "blind" in label:
        check("blind", label["blind"], (state.get("blind") or {}).get("name"))
    for field, path in NUMBERS.items():
        if field in label:
            value = state
            for key in path:
                value = (value or {}).get(key)
            check("numbers on the left panel", (field, label[field]), (field, value))
    for field, items in (("consumables", state.get("consumables")), ("shop", (state.get("shop") or {}).get("items"))):
        if field in label:
            left = Counter(i["name"] for i in items or [])
            for name in label[field]:
                check("consumables and shop", name, name if left[name] > 0 else sorted(left))
                left[name] -= 1
    return out


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    labels = json.loads((Path(__file__).parent / "screenshots.json").read_text())
    client = OpenAI(api_key=settings.model_access_key, base_url=settings.inference_base_url, max_retries=2)
    models = settings.vision_models.split(",")

    def read(label: dict) -> dict:
        reading = vision_read.read_screenshot(client, models, label["image"].copy())
        return grade(label, vision_read.state_from_reading(reading) if reading else None)

    with ThreadPoolExecutor(6) as pool:
        for label, image in zip(labels, pool.map(load, labels)):
            label["image"] = image
        grades = list(pool.map(read, labels * runs))

    totals, misses = defaultdict(list), Counter()
    for result in grades:
        for field, checks in result.items():
            totals[field] += [ok for ok, _ in checks]
            misses.update(text for ok, text in checks if not ok)
    print(f"{len(labels)} screenshots, read {runs} times each by {models[0]}")
    for field, checks in totals.items():
        print(f"{field:32} {sum(checks) / len(checks):7.1%}   {sum(checks)} of {len(checks)}")
    every = [ok for checks in totals.values() for ok in checks]
    print(f"{'everything':32} {sum(every) / len(every):7.1%}   {sum(every)} of {len(every)}")
    print("\nMisses, and in how many of the runs:")
    for text, count in misses.most_common():
        print(f"  {count}/{runs}  {re.sub(r'[{}]', '', text)}")


if __name__ == "__main__":
    main()
