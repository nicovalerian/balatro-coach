"""
How often answers are right, with the coach and with the same model on its own.

    python evals/answer_eval.py [rule questions] [best-play questions]

Rules: asks what a joker, card, voucher, tag and so on does. Right when every number in its rule
(app/game/rules.json, from the Balatro wiki) is in the answer.
Best play: gives random hands with two jokers. Right when the answer gives the highest possible
score, as worked out by the play solver.
"""
from __future__ import annotations

import asyncio
import random
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings  # noqa: E402
from app.game.details import board_for  # noqa: E402
from app.game.rules import RULES  # noqa: E402
from app.llm.play_solver import ON_HAND, ON_RANK, ON_SUIT, SYMBOLS, solve  # noqa: E402
from app.main import _get_coach  # noqa: E402

WORDS = {"one": "1", "once": "1", "two": "2", "twice": "2", "double": "2", "doubles": "2", "doubled": "2", "three": "3",
         "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "ten": "10", "half": "0.5", "halves": "0.5"}
ASK = {
    "blind": "In Balatro, what does the blind {} do, what score does it need compared to the base, and what does it pay?",
    "joker": "In Balatro, what exactly does the joker {} do? Give every number.",
}
ALONE = "You are an expert on the game Balatro. Answer the question exactly and briefly."


def numbers(text: str) -> set[str]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    text = re.sub(r"[a-z]+", lambda m: WORDS.get(m.group(), m.group()), text)
    return {f"{float(n):g}" for n in re.findall(r"\d+(?:\.\d+)?", text)}


def rule_questions(count: int, rng: random.Random) -> list[dict]:
    """Spread evenly over the kinds, using only rules that have a number to check."""
    kinds = defaultdict(list)
    for name, rule in RULES.items():
        text = rule["text"].split(". Never on")[0]
        for other in RULES:  # Four Fingers and 8 Ball aren't amounts
            text = text.replace(other, "")
        needs = numbers(text)
        if needs:
            kinds[rule["kind"]].append({"set": rule["kind"], "needs": needs, "text": rule["text"],
                                        "ask": ASK.get(rule["kind"], f"In Balatro, what exactly does {{}} ({rule['kind']}) do? Give every number.").format(name)})
    for questions in kinds.values():
        rng.shuffle(questions)
    out = []
    # Jokers get half, because they are what people ask about most.
    out += [kinds["joker"].pop() for _ in range(min(count // 2, len(kinds["joker"])))]
    del kinds["joker"]
    while len(out) < count and any(kinds.values()):
        out += [q.pop() for q in kinds.values() if q][: count - len(out)]
    return out


def play_questions(count: int, rng: random.Random) -> list[dict]:
    names = [*ON_SUIT, *ON_RANK, *ON_HAND]
    deck = [(rank, symbol) for rank in ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"] for symbol in SYMBOLS.values()]
    out = []
    while len(out) < count:
        jokers = rng.sample(names, 2)
        ask = f"My hand in Balatro is {' '.join(r + s for r, s in rng.sample(deck, 8))}. My jokers are {jokers[0]} and {jokers[1]}. All hands are level 1. What is the best play and its exact score?"
        board, _ = board_for(ask, None)
        answer = solve(board)
        if answer and len(board["hand"]) == 8 and len(board["jokers"]) == 2:
            out.append({"set": "best play", "needs": {f"{answer.best.score}"}, "text": answer.summary(), "ask": ask})
    return out


def main() -> None:
    rng = random.Random(2026)
    rules = rule_questions(int(sys.argv[1]) if len(sys.argv) > 1 else 100, rng)
    plays = play_questions(int(sys.argv[2]) if len(sys.argv) > 2 else 30, rng)
    coach = _get_coach()

    def ask_coach(question: dict) -> str:
        async def run() -> str:
            return "".join([part async for part in coach.stream_response(question["ask"])])

        answer = asyncio.run(run())
        # The solver's own line comes first and is right by definition: check what the model says after it.
        return re.sub(r"\A(?:>.*\n)+", "", answer)

    def ask_alone(question: dict) -> str:
        reply = coach._client.chat.completions.create(
            model=settings.model, max_tokens=settings.max_output_tokens,
            messages=[{"role": "system", "content": ALONE}, {"role": "user", "content": question["ask"]}],
        )
        return reply.choices[0].message.content or ""

    questions = rules + plays
    with ThreadPoolExecutor(10) as pool:
        with_app, alone = pool.map(ask_coach, questions), pool.map(ask_alone, questions)
        answers = {"coach": list(with_app), "model alone": list(alone)}

    print(f"{len(rules)} rule questions and {len(plays)} best-play questions, answered by {settings.model}")
    for who, texts in answers.items():
        right = [q["needs"] <= numbers(text) for q, text in zip(questions, texts)]
        for title, part in (("rules", right[: len(rules)]), ("best play", right[len(rules) :])):
            if part:
                print(f"{who:12} {title:10} {sum(part) / len(part):7.1%}   {sum(part)} of {len(part)}")
    print("\nThe coach's misses:")
    for question, text in zip(questions, answers["coach"]):
        if missing := question["needs"] - numbers(text):
            print(f"- {question['ask']}\n  rule: {question['text']}\n  not in the answer: {sorted(missing)}\n  answer: {text[:500]!r}")


if __name__ == "__main__":
    main()
