import re

import pytest

from app.cv.joker_names import ALL_JOKER_NAMES
from app.game.details import board_for
from app.llm import play_solver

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


def solve(*args, **kwargs):
    answer = play_solver.solve(*args, **kwargs)
    return answer.note() if answer else ""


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
    assert "Square Joker (needs its current value), Yorick" in note and "1,572,888 short" in note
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
    assert solve({"hand": [{"rank": None, "suit": None}, card("AS")]}) == ""
    assert solve(None) == ""


# ── Every joker ──────────────────────────────────────────────────────────────


def test_every_joker_is_in_exactly_one_group():
    groups = [
        play_solver.ON_SUIT, play_solver.ON_RANK, play_solver.ON_HAND, play_solver.GROWS, play_solver.SWITCHED,
        play_solver.NAMES_A_CARD, play_solver.PASSIVE, play_solver.SPECIAL, play_solver.NO_SCORE,
    ]
    listed = [name for group in groups for name in group]
    assert len(listed) == len(set(listed)) and set(listed) == ALL_JOKER_NAMES


@pytest.mark.parametrize("name", sorted(ALL_JOKER_NAMES))
def test_every_joker_can_be_scored_next_to_any_other(name):
    hand = ["KS:steel", "KH:glass", "2C:lucky", "2D:wild", "9S:stone", "QH", "8D:gold"]
    assert score(solve(state(hand, ["Blueprint", name, "Cavendish", "Brainstorm"], resources={"hands": 1, "discards": 0, "money": 9}))) > 0


def jokers(*owned, **extra):
    """Jokers with details: ("Yorick", {"value": 3})"""
    return [{"name": n, "edition": "base", **d} for n, d in ((o, {}) if isinstance(o, str) else o for o in owned)]


PAIR = ["KS", "KH"]  # 30 x 2
FLUSH = ["KH", "9H", "7H", "4H", "2H"]  # 35 + 32 = 67 x 4
RUN = ["9S", "8H", "7D", "6C", "5S"]  # 30 + 35 = 65 x 4


@pytest.mark.parametrize(
    "hand, owned, extra, expected",
    [
        # Jokers that grow, with their gain for this hand
        (PAIR, [("Yorick", {"value": 3})], {}, 30 * 6),
        (PAIR, [("Green Joker", {"value": 12})], {}, 30 * 15),
        (PAIR, [("Ride the Bus", {"value": 12})], {}, 30 * 2),  # kings score, so it resets first
        (["9S", "9H"], [("Ride the Bus", {"value": 12})], {}, 28 * 15),
        (RUN, [("Runner", {"value": 30})], {}, (65 + 45) * 4),
        (["9S", "9H", "4S", "4C"], [("Square Joker", {"value": 8})], {}, (20 + 26 + 12) * 2),
        (["9S", "9H", "4S", "4C"], [("Spare Trousers", {"value": 4})], {}, 46 * 8),
        (["2S", "2H"], [("Wee Joker", {"value": 16})], {}, (14 + 16 + 16) * 2),
        (PAIR, [("Popcorn", {"value": 16}), ("Ice Cream", {"value": 85})], {}, 115 * 18),
        # Vampire eats the glass before it doubles anything
        (["KS:glass", "KH"], [("Vampire", {"value": 1.4})], {}, 30 * 2 * 1.5),
        (["KS:glass", "KH:mult"], ["Midas Mask"], {}, 60),
        # Worked out from the board
        (PAIR, ["Blue Joker"], {"deck_left": 40}, 110 * 2),
        (PAIR, ["Erosion"], {"deck_total": 45}, 30 * 30),
        (PAIR, ["Joker Stencil"], {"joker_slots": 5}, 30 * 10),
        # On or off
        (PAIR, [("Loyalty Card", {"active": True})], {}, 240),
        (PAIR, [("Card Sharp", {"active": False})], {}, 60),
        # A suit or card named on the joker
        (FLUSH, [("Ancient Joker", {"suit": "Hearts"})], {}, int(67 * 4 * 1.5**5)),
        (PAIR, [("The Idol", {"rank": "K", "suit": "Hearts"})], {}, 120),
        # Hands within hands: this flush holds a pair of kings
        (["KH", "KH", "7H", "4H", "2H"], ["The Duo"], {}, (35 + 33) * 8),
        # Changing what counts
        (["KH", "9H", "7H", "4H", "2S"], ["Four Fingers"], {}, (35 + 30) * 4),
        (["9S", "7H", "6D", "4C", "2S"], ["Shortcut"], {}, (30 + 28) * 4),
        (["KH", "9D", "7H", "4D", "2H"], ["Smeared Joker", "Lusty Joker"], {}, 67 * 19),
        (["KS", "KH", "9D"], ["Splash"], {}, 39 * 2),
        (["9S", "9H"], ["Pareidolia", "Smiley Face", "Photograph"], {}, 28 * 19),  # (2 + 5) x 2 + 5
        # The rest
        (["KH", "9D", "KC", "9S"], ["Flower Pot"], {}, 58 * 6),
        (["KC", "KH"], ["Seeing Double"], {}, 120),
        (["KC", "KS"], ["Seeing Double"], {}, 120),
        (["KC", "KC"], ["Seeing Double"], {}, 60),
        (["KC"], ["Seeing Double", "Smeared Joker"], {}, 30),  # the game's own bug: 15 x 1 x 2
        (PAIR, ["Baseball Card", "Mime", "Juggler", "Hack"], {}, 30 * 2 * 1.5**2),
        ([card("KS", "red"), "KH"], ["Hiker"], {}, (30 + 10 + 5) * 2),
        (PAIR, ["Bloodstone"], {}, 60),
        (PAIR, ["Bloodstone", "Oops! All 6s"], {}, 90),
        ([card("KS", "gold"), "KH"], ["Bull"], {"resources": {"money": 10}}, (30 + 26) * 2),
        ([card("KS", "gold"), "KH"], ["Bootstraps"], {"resources": {"money": 12}}, 30 * 8),
        # Raised Fist takes the rightmost of the lowest cards
        # Bosses, decks and vouchers
        (PAIR, ["Joker"], {"blind": {"name": "The Flint"}}, 25 * 5),
        (["KS", "KC"], ["Smeared Joker"], {"blind": {"name": "The Goad"}}, 20),
        (["9S", "9C"], ["Pareidolia"], {"blind": {"name": "The Plant"}}, 20),
        (["KS", "KC"], ["Chicot"], {"blind": {"name": "The Goad"}}, 60),
        (PAIR, [], {"deck": "Plasma Deck"}, 16 * 16),
        (PAIR, [], {"vouchers": ["Observatory"], "consumables": [{"name": "Mercury"}, {"name": "Pluto"}]}, 90),
        # A debuffed joker does nothing, and neither does its copy
        (PAIR, ["Blueprint", ("Cavendish", {"debuffed": True})], {}, 60),
    ],
)
def test_scores_match_the_game(hand, owned, extra, expected):
    assert score(solve({**state(hand), "jokers": jokers(*owned), **extra})) == expected


def test_raised_fist_takes_the_rightmost_of_the_lowest_cards():
    # The steel three multiplies first, then the other three adds: 2 x 1.5 + 6
    assert score(solve(state(["KS", "KH", "3S:steel", "3H"], ["Raised Fist"]), only=[0, 1])) == 30 * 9


def test_the_arm_lowers_the_level_first():
    blind = {"blind": {"name": "The Arm"}}
    assert score(solve(state(PAIR, **blind), {"Pair": 2})) == 60
    assert score(solve(state(PAIR, **blind))) == 60


def test_supernova_uses_the_times_played():
    assert score(solve(state(PAIR, ["Supernova"]), None, {"Pair": 7})) == 30 * 10
    assert "Supernova (needs times this hand was played)" in solve(state(PAIR, ["Supernova"]))


def test_lucky_rolls_are_named_not_counted():
    note = solve(state(["KS:lucky", "KH"], ["Misprint", "Bloodstone"]))
    assert score(note) == 60 and "it scores 1,680" in note  # 30 x ((2 + 20) x 1.5 + 23)


def test_hands_the_game_way():
    def name(*hand):
        return re.search(r"Hand: ([\w ]+), level", solve(state(hand, blind={"name": "The Psychic"}))).group(1)

    assert name("AH", "KH", "QH", "JH", "10H") == "Royal Flush"
    assert name("AH", "2D", "3C", "4S", "5H") == "Straight"
    assert name("QH", "KD", "AC", "2S", "3H") == "High Card"
    assert name(*["AH"] * 5) == "Flush Five"
    assert name("AH", "AH", "AH", "KH", "KH") == "Flush House"


# ── Typed details ────────────────────────────────────────────────────────────


def ask(message, game_state=None, earlier=""):
    board, asked = board_for(message, game_state, earlier)
    return solve(board, only=asked)


def test_typed_cards_and_jokers_are_scored_together():
    assert score(ask("I hold K♠ K♥ with Joker (+4 Mult), Cavendish and Yorick at X2. Best play?")) == 30 * 6 * 6
    assert score(ask("glass KH and KS (steel, red seal), what do they score?")) == 40 * 4  # the red seal adds 10
    assert score(ask("a Flush: K 9 7 4 2 of hearts, my only joker is Photograph")) == 536
    # A joker still in the shop isn't owned
    assert score(ask("I have KS KH and Jolly Joker. Should I buy Cavendish?")) == 300


def test_typed_values_fill_in_the_screenshot():
    board = state(["KS", "KH", "3C"], ["Green Joker", "Cavendish"])
    assert "Green Joker (needs" in ask("best play?", board)
    assert score(ask("Green Joker is at +6. Best play?", board)) == 30 * 27
    assert score(ask("best play?", board, earlier="my green joker is +6")) == 30 * 27
    assert "value" not in board["jokers"][0]


def test_a_named_play_is_scored_as_asked():
    board = state(["KS", "KH", "9C", "9D"])
    note = ask("What does 9♣ 9♦ score?", board)
    assert "The play asked about" in note and score(note) == 56
    assert "Two Pair" in ask("should I discard 9C 9D?", board)


def test_words_are_not_cards():
    assert ask("As well as that, ah, I had 3 clubs in the deck") == ""
