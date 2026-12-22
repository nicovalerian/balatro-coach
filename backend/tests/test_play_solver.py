import re

from app.llm.play_solver import solve

SUITS = {"S": "Spades", "H": "Hearts", "C": "Clubs", "D": "Diamonds"}


def card(text, seal=None):
    face, _, enhancement = text.partition(":")
    return {"rank": face[:-1], "suit": SUITS[face[-1]], "enhancement": enhancement or None, "edition": "base", "seal": seal}


def state(hand, jokers=(), **extra):
    return {
        "hand": [c if isinstance(c, dict) else card(c) for c in hand],
        "jokers": [{"name": j, "edition": "base"} for j in jokers],
        **extra,
    }


def score(note):
    return int(re.search(r"mult = ([\d,]+)", note).group(1).replace(",", ""))


def test_pair_of_kings_with_joker_and_cavendish():
    # (10 + 20) x (2 + 4) x 3
    assert score(solve(state(["KS", "KH"], ["Joker", "Cavendish"]))) == 540


def test_photograph_doubles_the_first_face_card():
    # (35 + 32) x 4 x 2
    assert score(solve(state(["KH", "9H", "7H", "4H", "2H"], ["Photograph"]))) == 536


def test_joker_order_is_suggested_when_it_matters():
    note = solve(state(["KS", "KH"], ["Cavendish", "Joker"]))
    assert score(note) == 300 and "ordered Joker, Cavendish, it scores 540" in note


def test_eight_aces_from_a_real_screenshot():
    hand = ["AS:glass", "AS:bonus", "AS:glass", "AH", "AC:lucky", card("AC", "red"), "AD:mult", "AD:glass"]
    jokers = ["Square Joker", "Scholar", "Mime", "Yorick", "Yorick"]
    note = solve(state(hand, jokers, blind={"target": 1650000}))
    # 120 + 6 x 11 + 6 x 20 = 306 chips. Mult runs card by card, and Scholar's +4 comes after each
    # Glass doubling: 12, +8 red seal, +8 mult card, then x2 +4 three times = 60, 124, 252.
    assert "306 chips × 252 mult = 77,112" in note
    assert "Square Joker, Yorick" in note and "1,572,888 short" in note
    order = note.split("order: ")[1].split("\n")[0]
    assert order.index("mult") < order.index("glass")


def test_high_card_scores_only_the_highest_and_half_joker_counts():
    # (5 + 11) x (1 + 20)
    note = solve(state(["AS", "KD", "QC", "10S"], ["Mime", "Credit Card", "Half Joker", "Ceremonial Dagger"]))
    assert score(note) == 336 and "Ceremonial Dagger" in note and "Credit Card" not in note


def test_steel_and_baron_pay_from_the_hand_and_mime_repeats_them():
    # Pair of aces: 32 x 2, then the held steel king gives 1.5 x 1.5, twice with Mime
    assert score(solve(state(["AS", "AH", "KS:steel"], ["Baron", "Mime"]))) == int(32 * 2 * 1.5**4)


def test_boss_blinds():
    eye = {"name": "The Goad", "effect": "All Spade cards are debuffed", "target": 600}
    assert score(solve(state(["AS", "AH"], blind=eye))) == 42  # the ace of spades adds nothing
    five = solve(state(["AH", "AC", "KD", "9H", "7D", "4C", "3S", "3C"], blind={"effect": "Must play 5 cards"}))
    assert five.split("order: ")[1].split("\n")[0].count(",") == 4 and "Two Pair" in five


def test_blueprint_copies_and_wild_makes_a_flush():
    assert score(solve(state(["KS", "KH"], ["Blueprint", "Cavendish"]))) == 540
    assert "Hand: Flush" in solve(state(["KH", "9H", "7H", "4H", "2S:wild"]))


def test_no_answer_rather_than_a_wrong_one():
    assert solve(state(["AS", "AH"], ["Four Fingers"])) == ""
    assert solve({"hand": [{"rank": None, "suit": None}, card("AS")]}) == ""
    assert solve(None) == ""
