import pytest
from app.cv.joker_names import ALL_JOKER_NAMES
from app.cv.vision_read import name_by_art, name_shop_by_art, parse_reading, state_from_reading
from app.game.details import board_for
from app.llm.hand_eval import parse_levels_from_text
from app.llm.play_solver import solve

def test_parse_reading_keeps_known_values_only():
    reading = parse_reading(
        'Here: {"jokers": [{"name": "square joker", "edition": "foil"}, {"name": "Made Up"}],'
        ' "hand": [{"rank": "a", "suit": "spades", "enhancement": "Steel"}, {"rank": "1", "suit": "Spades"}]}'
    )
    assert [j["name"] for j in reading["jokers"]] == ["Square Joker", None]
    assert reading["hand"] == [
        {"rank": "A", "suit": "Spades", "enhanced": True, "enhancement": "steel", "edition": "base", "seal": None,
         "debuffed": False}
    ]


def test_parse_reading_rejects_junk():
    assert parse_reading("no json") is None
    assert parse_reading("{broken}") is None


def test_levels_from_text():
    assert parse_levels_from_text("level 3 Full House, flush is lvl 5 and Pair (level 2)") == {
        "Full House": 3,
        "Flush": 5,
        "Pair": 2,
    }
    assert parse_levels_from_text("Ante 3, a full house") == {}


def test_typed_level_changes_the_base_score():
    text = "Ks Kh Kd 7c 7d, level 3 Full House"
    summary = solve(board_for(text, None)[0], parse_levels_from_text(text)).summary()
    assert "134 × 8 = **1,072**" in summary


def test_follow_up_game_state_is_checked():
    from app.main import _parse_game_state

    assert _parse_game_state(None) is None
    assert _parse_game_state("[1]") is None
    assert _parse_game_state("x" * 30_000) is None
    state = _parse_game_state('{"ante": 4, "jokers": "bad", "resources": {"money": 9}, "sidebar": {"x": 1}}')
    assert state["jokers"] == [] and state["resources"] == {"money": 9} and "sidebar" not in state


def test_art_names_win_and_land_on_the_nearest_card():
    model = [
        {"name": "Mime", "slot": 0, "edition": "foil", "x": 0.30},
        {"name": None, "slot": 1, "edition": "base", "x": 0.41},
        {"name": "Joker", "slot": 2, "edition": "base", "x": 0.52},
    ]
    art = [{"name": "Scholar", "x": 0.42, "score": 0.95}, {"name": "Yorick", "x": 0.53, "score": 0.95}]
    named = name_by_art(model, art)
    assert [j["name"] for j in named] == ["Mime", "Scholar", "Yorick"] and named[0]["edition"] == "foil"
    # A doubtful match is dropped when there are more matches than cards.
    unsure = [*art, {"name": "Red Card", "x": 0.8, "score": 0.86}]
    assert [j["name"] for j in name_by_art(model[1:], unsure)] == ["Scholar", "Yorick"]


def test_reading_becomes_the_state():
    state = state_from_reading(
        parse_reading(
            '{"jokers": [{"name": "?"}], "hand": [{"rank": "3", "suit": "Clubs"}], "blind": "The Goad",'
            ' "target": "1,340,000", "money": 8, "ante": 1, "hands": null, "consumables": ["Ouija"]}'
        )
    )
    assert state["screen_type"] == "hand" and state["low_confidence"] is False
    assert state["blind"] == {"name": "The Goad", "target": 1340000}
    assert state["resources"] == {"money": 8} and state["ante"] == 1
    assert state["jokers"][0]["name"] == "Joker 1 (unidentified)"
    assert state["consumables"] == [{"name": "Ouija"}]


def test_shop_jokers_and_vouchers_take_the_name_of_their_art():
    items = [{"name": n} for n in ("Raised Fist", "Showman", "Overstock", "Buffoon Pack", "K of Hearts")]
    art = [{"name": n, "x": 0.5, "score": 0.95} for n in ("Raised Fist", "Hack", "Planet Merchant")]
    assert [i["name"] for i in name_shop_by_art(items, art)] == [
        "Raised Fist", "Hack", "Planet Merchant", "Buffoon Pack", "K of Hearts",
    ]
    # One joker the art didn't recognise keeps the model's name, and one the model missed is added.
    assert [i["name"] for i in name_shop_by_art(items[:2], art[:1])] == ["Raised Fist", "Showman"]
    assert [i["name"] for i in name_shop_by_art(items[:1], art[:2])] == ["Raised Fist", "Hack"]


def test_everything_else_on_screen_is_read():
    reading = parse_reading(
        '{"jokers": [{"name": "Green Joker", "stickers": ["Eternal", "shiny"], "text": "+1 Mult per hand (Currently +12 Mult)"},'
        ' {"name": "The Order", "debuffed": true}], "hand": [], "consumables": ["LOVERS", "Urnaus"],'
        ' "shop": [{"name": "Mega Celestial pack", "price": 8}, {"name": "Overstock"}, {"name": "K of Hearts"}],'
        ' "blind": "the goad", "joker_slots": 5, "deck_left": 44, "deck_total": 52, "hand_type": "Two Pair", "hand_level": 3}'
    )
    state = state_from_reading({**reading, "jokers": name_by_art(reading["jokers"], [])})
    green, order = state["jokers"]
    assert green["value"] == 12 and green["stickers"] == ["eternal"] and order["debuffed"]
    assert [c["name"] for c in state["consumables"]] == ["The Lovers", "Uranus"]
    assert [i["name"] for i in state["shop"]["items"]] == ["Mega Celestial Pack", "Overstock", "K of Hearts"]
    assert state["blind"]["name"] == "The Goad" and state["hand_levels"] == {"Two Pair": 3}
    assert (state["joker_slots"], state["deck_left"], state["deck_total"]) == (5, 44, 52)


def test_all_150_jokers_are_known():
    assert len(ALL_JOKER_NAMES) == 150 and {"Golden Joker", "Canio", "To Do List"} <= ALL_JOKER_NAMES


def _fresh_limits(monkeypatch, visitor, site):
    from app import main

    clock = [1000.0]
    monkeypatch.setattr(main, "_hits", {})
    monkeypatch.setattr(main, "_site_hits", [])
    monkeypatch.setattr(main, "VISITOR_LIMITS", visitor)
    monkeypatch.setattr(main, "SITE_LIMIT", site)
    monkeypatch.setattr(main.time, "monotonic", lambda: clock[0])
    return main._rate_limit_wait, clock


def test_visitor_limits_cover_bursts_and_the_day(monkeypatch):
    ask, clock = _fresh_limits(monkeypatch, ((2, 600), (3, 86_400)), (100, 86_400))
    assert [ask("a"), ask("a")] == [0, 0]
    assert ask("a") == 600
    assert ask("b") == 0
    clock[0] += 601
    assert ask("a") == 0
    clock[0] += 601
    assert ask("a") > 80_000


def test_site_limit_covers_every_visitor(monkeypatch):
    ask, _ = _fresh_limits(monkeypatch, ((20, 600),), (3, 86_400))
    assert [ask(ip) for ip in "abc"] == [0, 0, 0]
    assert ask("d") == 86_400


def test_wee_joker_is_told_from_joker_by_its_size():
    from app.cv.joker_art import _joker_or_wee

    big, wee, other = ({"name": n, "width": w} for n, w in (("Wee Joker", 0.09), ("Joker", 0.063), ("Mime", 0.09)))
    assert _joker_or_wee(big, [big, other], 0.07) == "Joker"
    assert _joker_or_wee(wee, [wee, other], 0.07) == "Wee Joker"
    assert _joker_or_wee(wee, [wee], 0.07) == "Wee Joker"
    assert _joker_or_wee(other, [other], 0.07) == "Mime"


@pytest.mark.parametrize("places", [(31, 57), (310, 570)])
def test_joker_places_are_read_in_percent_or_thousandths(places):
    reading = parse_reading('{"jokers": [{"name": "Mime", "x": %d}, {"name": "Yorick", "x": %d}]}' % places)
    assert [j["x"] for j in reading["jokers"]] == [0.31, 0.57]
