"""
Write app/game/rules.json: what every joker, consumable, voucher, tag, blind, deck, stake, booster
pack and card modifier does, from the tables on the community wiki.

    python scripts/build_rules.py

The file is committed. Run this again only after a game update, and read the diff.
"""
import json
import re
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.cv.joker_names import ALL_JOKER_NAMES
from app.rag.ingest import HEADERS, WIKI_API

OUT = Path(__file__).parent.parent / "app" / "game" / "rules.json"
COUNTS = {
    "joker": 150, "tarot": 22, "planet": 12, "spectral": 18, "voucher": 32, "tag": 24, "blind": 30,
    "deck": 15, "stake": 8, "enhancement": 8, "seal": 4, "edition": 4, "sticker": 3, "booster pack": 15,
}

# The tables for these are laid out for reading, not parsing, and they are short.
BY_HAND = {
    "enhancement": {
        "Bonus Card": "+30 chips when scored, on top of its rank",
        "Mult Card": "+4 Mult when scored",
        "Wild Card": "Counts as every suit",
        "Glass Card": "X2 Mult when scored, then a 1 in 4 chance to be destroyed",
        "Steel Card": "X1.5 Mult while it stays in hand",
        "Stone Card": "+50 chips, has no rank or suit, and always scores",
        "Gold Card": "$3 if it is in hand at the end of the round",
        "Lucky Card": "1 in 5 chance for +20 Mult and 1 in 15 chance to win $20 when scored",
    },
    "seal": {
        "Gold Seal": "Earn $3 when this card is played and scores",
        "Red Seal": "Retriggers this card once, whether it scores or acts from the hand",
        "Blue Seal": "Creates the Planet card for the round's final poker hand if held in hand at the end of the round (must have room)",
        "Purple Seal": "Creates a Tarot card when discarded (must have room)",
    },
    "edition": {
        "Foil": "+50 chips",
        "Holographic": "+10 Mult",
        "Polychrome": "X1.5 Mult",
        "Negative": "+1 joker slot on a joker, +1 consumable slot on a consumable",
    },
    "sticker": {
        "Eternal": "This joker can't be sold or destroyed",
        "Perishable": "This joker is debuffed for good after 5 rounds",
        "Rental": "This joker costs $1 to buy, then $3 at the end of every round",
    },
}
# Cells whose line breaks carried the meaning, or that need the board to make sense.
REWORDED = {
    "Joker Stencil": "X1 Mult for each empty joker slot, counting Joker Stencil's own slot as empty",
    "Loyalty Card": "X4 Mult on every 6th hand played, nothing on the five before it",
    "Mime": "Retriggers the abilities of cards held in hand (Steel, Baron, Shoot the Moon, Raised Fist and so on)",
    "Gros Michel": "+15 Mult. 1 in 6 chance to be destroyed at the end of the round",
    "Cavendish": "X3 Mult. 1 in 1000 chance to be destroyed at the end of the round. Only appears once Gros Michel has been destroyed",
    "Supernova": "Adds the number of times this poker hand has been played this run to Mult, this play included",
    "Ride the Bus": "Gains +1 Mult for each hand in a row without a scoring face card, and drops to 0 when one scores",
    "Ice Cream": "+100 Chips, minus 5 Chips for every hand played",
    "Popcorn": "+20 Mult, minus 4 Mult at the end of every round",
    "Ramen": "X2 Mult, minus X0.01 Mult for every card discarded",
    "Green Joker": "Gains +1 Mult per hand played, loses 1 Mult per discard",
    "To Do List": "Earn $4 if the played hand is the type named on the card. The type changes every round",
    "Vampire": "Gains X0.1 Mult per scoring enhanced card, and removes the enhancement before the card scores",
    "Midas Mask": "Played face cards that score become Gold cards before they score, losing any other enhancement",
    "Obelisk": "Gains X0.2 Mult for each hand in a row that isn't your most played hand type, and resets when it is",
    "Erosion": "+4 Mult for each card your full deck is below its starting size (52 for most decks)",
    "Ancient Joker": "Played cards of the suit named on the card give X1.5 Mult when scored. The suit changes every round",
    "Castle": "Gains +3 Chips per discarded card of the suit named on the card. The suit changes every round",
    "Mail-In Rebate": "Earn $5 for each discarded card of the rank named on the card. The rank changes every round",
    "Mr. Bones": "Prevents losing if you scored at least 25% of the target, then destroys itself",
    "The Idol": "Played cards of the exact rank and suit named on the card give X2 Mult when scored. The card changes every round",
    "Flower Pot": "X3 Mult if the scoring cards include a Diamond, a Club, a Heart and a Spade. Needs at least 4 scoring cards",
    "Seeing Double": "X2 Mult if a Club and a card of any other suit both score",
    "Yorick": "Gains X1 Mult for every 23 cards discarded",
    "Blueprint": "Copies the ability of the joker to its right. Passive jokers such as Four Fingers can't be copied",
    "Brainstorm": "Copies the ability of the leftmost joker. Passive jokers such as Four Fingers can't be copied",
    "Oops! All 6s": "Doubles all listed probabilities (1 in 3 becomes 2 in 3), good and bad",
    "The Fool": "Creates a copy of the last Tarot or Planet card used this run, except The Fool",
    "Death": "Select 2 cards: the left one becomes a copy of the right one",
    "Ouija": "Converts all cards in hand to a single random rank, -1 hand size",
    "Reroll Glut": "Rerolls cost another $2 less (upgrade of Reroll Surplus)",
    "Blank": "Does nothing, but leads to Antimatter",
    "Overstock Plus": "Another +1 card slot in the shop (upgrade of Overstock)",
    "Double Tag": "Gives a copy of the next selected tag, except Double Tag",
    "Orbital Tag": "Upgrades the poker hand named on the tag by 3 levels",
    "The Ox": "Playing your most played hand sets money to $0. Score 2x base, pays $5, from ante 6",
    "The Hook": "Discards 2 random held cards each time a hand is played, before it scores. Score 2x base, pays $5",
    "Green Deck": "At the end of each round earn $2 per remaining hand and $1 per remaining discard, but no interest",
    "Black Deck": "+1 joker slot, -1 hand every round",
    "Nebula Deck": "Start with the Telescope voucher, -1 consumable slot",
    "Plasma Deck": "Chips and Mult are averaged before they multiply, and blinds need X2 the score",
}
PACKS = {
    "Arcana Pack": ("Tarot cards", 3, "to use at once"),
    "Celestial Pack": ("Planet cards", 3, "to use at once"),
    "Spectral Pack": ("Spectral cards", 2, "to use at once"),
    "Standard Pack": ("playing cards", 3, "to add to the deck"),
    "Buffoon Pack": ("jokers", 2, "to keep (must have room)"),
}


def tables(page: str) -> list[list[str]]:
    """Every table row on a page, as cleaned cell texts."""
    reply = requests.get(
        WIKI_API,
        params={"action": "parse", "prop": "text", "redirects": 1, "page": page, "format": "json"},
        headers=HEADERS,
        timeout=30,
    )
    reply.raise_for_status()
    soup = BeautifulSoup(reply.json()["parse"]["text"]["*"], "html.parser")
    for junk in soup.select(".noprint, .navbox, .toc, style, script"):
        junk.decompose()
    return [[tidy(cell.get_text(" ", strip=True)) for cell in row.find_all(["td", "th"])] for row in soup.find_all("tr")]


def cannot_be(sticker: str) -> list[str]:
    """The jokers a sticker never appears on, from the list on its own page."""
    names = sorted({row[0] for row in tables(sticker) if len(row) == 3 and row[0] in ALL_JOKER_NAMES})
    if not 8 <= len(names) <= 30:
        sys.exit(f"Expected a short list of jokers that can't be {sticker}, found {len(names)}")
    return names


def tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\(Currently[^)]*\)|\(Will give[^)]*\)|\(Drag to rearrange\)|5 remaining$|\(Currently.*?/2\)", "", text)
    text = re.sub(r"\s+([,.):])", r"\1", text)
    text = text.replace("Joker Stencil included", "(Joker Stencil included)").replace("all card held", "all cards held")
    return re.sub(r"\s+", " ", text).strip(" .")


def main() -> None:
    rules: dict[str, dict] = {}

    def add(kind: str, name: str, text: str, **extra) -> None:
        if name and name not in rules:
            rules[name] = {"kind": kind, "text": REWORDED.get(name, text), **{k: v for k, v in extra.items() if v}}

    for row in tables("Jokers"):
        if len(row) >= 8 and row[0].isdigit() and row[1] in ALL_JOKER_NAMES:
            cost = int(row[3].strip("$")) if row[3].startswith("$") else None
            add("joker", row[1], row[2], rarity=row[4], cost=cost)
    for kind, page in (("tarot", "Tarot cards"), ("planet", "Planet Cards"), ("spectral", "Spectral Cards")):
        for row in tables(page)[1 : COUNTS[kind] + 1]:
            add(kind, row[1], row[2])
    for row in tables("Vouchers")[2:18]:
        for name, text, needs in ((row[0], row[1], ""), (row[2], row[3], f" (upgrade of {row[0]})")):
            add("voucher", name, text + needs)
    for row in tables("Tags")[1 : COUNTS["tag"] + 1]:
        add("tag", row[1], row[2])
    for row in tables("Blinds"):
        if len(row) == 7 and row[5].startswith("$"):
            earliest = f", from ante {row[3]}" if row[3].isdigit() else ""
            add("blind", row[1], f"{row[2]}. Score {row[4]}, pays {row[5]}{earliest}")
    for row in tables("Decks"):
        if len(row) == 4 and row[0].isdigit():
            add("deck", row[1], row[2])
    for row in tables("Stakes")[1:]:
        if len(row) >= 4 and row[1].endswith("Stake"):
            add("stake", row[1], f"{row[3]}. Keeps the rules of every stake below it")
    for kind, entries in BY_HAND.items():
        for name, text in entries.items():
            never = f". Never on {', '.join(cannot_be(name))}" if name in ("Eternal", "Perishable") else ""
            add(kind, name, text + never)
    for name, (what, count, use) in PACKS.items():
        add("booster pack", name, f"Choose 1 of {count} {what} {use}", cost=4)
        add("booster pack", f"Jumbo {name}", f"Choose 1 of {count + 2} {what} {use}", cost=6)
        add("booster pack", f"Mega {name}", f"Choose 2 of {count + 2} {what} {use}", cost=8)

    found = {kind: sum(r["kind"] == kind for r in rules.values()) for kind in COUNTS}
    if found != COUNTS or REWORDED.keys() - rules.keys():
        sys.exit(f"The wiki's tables have changed. Expected {COUNTS}, found {found}")
    OUT.write_text(json.dumps(rules, ensure_ascii=False, indent=1) + "\n")
    print(f"Wrote {len(rules)} rules to {OUT}")


if __name__ == "__main__":
    main()
