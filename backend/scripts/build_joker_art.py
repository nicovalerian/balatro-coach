"""
Download a picture of every joker and voucher from the community wiki, for app/cv/joker_art.py to match against.

    python scripts/build_joker_art.py

Writes data/joker_art.npz (about 3 MB, not committed: the art belongs to the game's makers).
"""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import requests

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.cv.joker_art import ART_PATH, ART_W
from app.cv.joker_names import ALL_JOKER_NAMES
from app.game.rules import RULES
from app.rag.ingest import HEADERS

API = "https://balatrowiki.org/api.php"
WIDTH = ART_W * 2


def image_urls(names: list[str]) -> dict[str, str]:
    urls: dict[str, str] = {}
    for start in range(0, len(names), 50):
        reply = requests.get(
            API,
            params={
                "action": "query",
                "titles": "|".join(f"File:{name}.png" for name in names[start : start + 50]),
                "prop": "imageinfo",
                "iiprop": "url",
                "redirects": 1,
                "format": "json",
            },
            headers=HEADERS,
            timeout=30,
        )
        reply.raise_for_status()
        query = reply.json()["query"]
        asked = {r["to"]: r["from"] for r in query.get("redirects", [])}
        for page in query["pages"].values():
            if "imageinfo" in page:
                title = asked.get(page["title"], page["title"])
                urls[title.removeprefix("File:").removesuffix(".png")] = page["imageinfo"][0]["url"]
    return urls


def fetch(url: str) -> np.ndarray:
    """The card itself, without the clear space some have around them (Half Joker, Square Joker)."""
    reply = requests.get(url, headers=HEADERS, timeout=30)
    reply.raise_for_status()
    art = cv2.imdecode(np.frombuffer(reply.content, np.uint8), cv2.IMREAD_UNCHANGED)
    if art.shape[2] == 4:
        ys, xs = np.nonzero(art[..., 3] > 40)
        art = art[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
        alpha = art[..., 3:] / 255.0
        art = (art[..., :3] * alpha + 255 * (1 - alpha)).astype(np.uint8)
    return cv2.resize(art, (WIDTH, round(WIDTH * art.shape[0] / art.shape[1])), interpolation=cv2.INTER_AREA)


def main() -> None:
    names = sorted(ALL_JOKER_NAMES) + [name for name, rule in RULES.items() if rule["kind"] == "voucher"]
    urls = image_urls(names)
    missing = [name for name in names if name not in urls]
    if missing:
        print("No picture found for:", ", ".join(missing))
    art = []
    for name in (found := [n for n in names if n in urls]):
        art.append(fetch(urls[name]))
        time.sleep(0.05)
    ART_PATH.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ART_PATH, **dict(zip(found, art)))
    print(f"Saved {len(found)} pictures to {ART_PATH}")


if __name__ == "__main__":
    main()
