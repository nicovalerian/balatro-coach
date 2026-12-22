import pytest

from app.cv.joker_names import ALL_JOKER_NAMES
from app.game.details import board_for
from app.game.rules import RULES, closest, find_names, names_on_screen, rules_for


def test_every_joker_has_its_rule():
    assert {name for name, rule in RULES.items() if rule["kind"] == "joker"} == ALL_JOKER_NAMES


def test_every_card_type_is_complete():
    counts = {}
    for rule in RULES.values():
        counts[rule["kind"]] = counts.get(rule["kind"], 0) + 1
    assert counts == {
        "joker": 150, "tarot": 22, "planet": 12, "spectral": 18, "voucher": 32, "tag": 24, "blind": 30, "deck": 15,
        "stake": 8, "enhancement": 8, "seal": 4, "edition": 4, "sticker": 3, "booster pack": 15,
    }


def test_planets_match_the_hands_they_level():
    from app.llm.coach import RULES_GUARDRAILS_NOTE
    from app.llm.hand_eval import HAND_LEVEL_SCALING
    from app.llm.play_solver import PLANET_HAND

    assert set(PLANET_HAND) == {name for name, rule in RULES.items() if rule["kind"] == "planet"}
    for planet, hand in PLANET_HAND.items():
        chips, mult = HAND_LEVEL_SCALING[hand]
        assert RULES[planet]["text"] == f"Increases {hand} hand value by +{mult} Mult and +{chips} Chips"
        assert any(f"- {hand}:" in row and f"({planet})" in row for row in RULES_GUARDRAILS_NOTE.splitlines())


@pytest.mark.parametrize("name", [n for n in RULES if n != "Joker"])
def test_every_name_is_found_in_a_question(name):
    assert [found for found, _, _ in find_names(f"tell me about {name} please")] == [name]


def test_loose_spelling():
    found = [name for name, _, _ in find_names("blue print, oops all 6s, riff raff, seance, red seals and steel kings")]
    assert found == ["Blueprint", "Oops! All 6s", "Riff-Raff", "Séance", "Red Seal", "Steel Card"]
    assert find_names("is a joker good, what is the order of my jokers") == []
    assert closest("LOVERS", "tarot") == "The Lovers" and closest("Standard Mega Pack") == "Mega Standard Pack"
    assert closest("K of Hearts") is None


def test_rules_cover_the_question_and_the_board():
    state = {
        "jokers": [{"name": "Yorick", "edition": "negative", "stickers": ["rental"]}],
        "hand": [{"rank": "K", "enhancement": "steel", "seal": "blue", "edition": "base"}],
        "consumables": [{"name": "Ankh"}],
        "shop": {"items": [{"name": "Telescope"}, {"name": "K of Hearts"}]},
        "blind": {"name": "The Hook"},
    }
    assert set(names_on_screen(state)) == {
        "Yorick", "Negative", "Rental", "Steel Card", "Blue Seal", "Ankh", "Telescope", "The Hook",
    }
    text = rules_for("Should I skip for the Charm Tag?", [state])
    assert "Charm Tag (tag): Gives a free Mega Arcana Pack" in text and "every 23 cards discarded" in text


def test_questions_about_a_group_get_the_whole_group():
    assert rules_for("Which jokers give X Mult?", []).count("\n- ") == 150
    assert rules_for("what is the best voucher early on", []).count("\n- ") == 32
    assert rules_for("How many jokers can I hold?", []) == ""


def test_stickers_say_which_jokers_never_have_them():
    assert "Gros Michel" in RULES["Eternal"]["text"]
    assert "Wee Joker" in RULES["Perishable"]["text"]


@pytest.mark.parametrize(
    "said, order",
    [
        ("Baron, Mime and Blueprint on the far left", ["Blueprint", "Baron", "Mime"]),
        ("Brainstorm is rightmost, I also have Baron and Mime", ["Baron", "Mime", "Brainstorm"]),
        ("Blueprint to the left of Baron, then Mime", ["Blueprint", "Baron", "Mime"]),
        ("Mime, Baron, 3 hands left", ["Mime", "Baron"]),
    ],
)
def test_jokers_go_where_the_player_says(said, order):
    assert [j["name"] for j in board_for(said, None)[0]["jokers"]] == order
