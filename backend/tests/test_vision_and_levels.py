from app.cv.joker_names import ALL_JOKER_NAMES
from app.cv.vision_read import name_by_art, parse_reading, state_from_reading
from app.llm.hand_eval import (
    build_hand_eval_note_from_text,
    build_hand_eval_summary_from_text,
    parse_levels_from_text,
)

def test_parse_reading_keeps_known_values_only():
    reading = parse_reading(
        'Here: {"jokers": [{"name": "square joker", "edition": "foil"}, {"name": "Made Up"}],'
        ' "hand": [{"rank": "a", "suit": "spades", "enhancement": "Steel"}, {"rank": "1", "suit": "Spades"}]}'
    )
    assert [j["name"] for j in reading["jokers"]] == ["Square Joker", None]
    assert reading["hand"] == [
        {"rank": "A", "suit": "Spades", "enhanced": True, "enhancement": "steel", "edition": "base", "seal": None}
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
    summary = build_hand_eval_summary_from_text(text, level_overrides=parse_levels_from_text(text))
    assert "(90 + 44) × 8 = **1072**" in summary


def test_hand_from_screenshot_is_evaluated():
    state = {"hand": [{"rank": "A", "suit": s} for s in ("Spades", "Hearts", "Clubs", "Diamonds", "Spades", "Clubs")]}
    note = build_hand_eval_note_from_text("What now?", game_state=state)
    assert "Five of a Kind" in note and "worked out in code" in note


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
