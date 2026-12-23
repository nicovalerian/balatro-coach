# Balatro Coach

Upload a screenshot of your [Balatro](https://www.playbalatro.com/) run and it tells you the best play, with the exact score. You can also just ask what a card does.

**Try it: [balatro-coach.vercel.app](https://balatro-coach.vercel.app)**

![A coach reply listing five Aces to play in order with the exact score, under a strip showing the run's ante, money and jokers](docs/screenshot.webp)

Language models are bad at Balatro. The model behind this app got 41 of 100 questions about the game's rules right on its own, and gave the best play with its exact score for 8 of 30 random hands. So the model does the reading and the explaining, and code does the arithmetic: a solver tries every play, and the exact rule of every card involved goes into the prompt. With that, the same model gets 99 of 100 and all 30.

## How it works

1. A vision model reads the cards, blind, target, money, shop and consumables in about two seconds.
2. `cv/joker_art.py` names the jokers, and the jokers and voucher in the shop, by matching their pictures.
3. If no vision model answers, the local YOLO and OCR reader takes over. It is slower and misses
   overlapping cards.
4. `llm/play_solver.py` tries every play and works out the best one and its exact score.
5. `game/rules.py` adds the exact rule of every card named in the question or on the screen. The table (`game/rules.json`) holds all 150 jokers and every Tarot, Planet, Spectral, voucher, tag, blind, deck, stake, enhancement, seal, edition, sticker and booster pack. It comes from the [Balatro Wiki](https://balatrowiki.org); after a game update, run `python scripts/build_rules.py`.
6. The chat model explains that play with those rules and the guides found for it.

A screenshot doesn't show how far a joker such as Yorick or Green Joker has grown. Type it ("Yorick is at X3") and the score counts it. Otherwise the answer says which jokers it left out.

A screenshot question costs about $0.0006 with the default models, and a typed one about $0.0003 (December 2026 prices).

## Accuracy

Two scripts in `backend/evals/` measure the whole coach with the real model. They need `MODEL_ACCESS_KEY` and cost a little to run. Results from 22 Dec 2026 with `meta/muse-ember-1.1`:

**Reading screenshots** (`python evals/screenshot_eval.py 5`): 12 real screenshots labelled by hand, each read 5 times.

| What is read | Right |
|---|---|
| Rank and suit of playing cards | 345 of 345 |
| Joker names | 195 of 195 |
| Numbers on the left panel | 260 of 260 |
| Consumables and shop | 65 of 65 |
| Joker editions | 188 of 195 (96.4%) |
| Enhancement, edition, seal or debuff on special cards | 55 of 65 (84.6%) |
| Everything scored | 1,533 of 1,550 (98.9%) |

The first run scored 96.7%, with 89.7% on joker names. Its misses led to fixes that were then measured on the same 12 screenshots, so expect somewhat less on new ones. Five jokers whose picture has since changed or that can't be told by eye aren't scored.

**Answers** (`python evals/answer_eval.py`): the coach against the same model without the rules, the solver or retrieval.

| Question | Coach | Model alone |
|---|---|---|
| What a joker, card, voucher, tag or blind does (100) | 99% | 41% |
| Best play and its exact score for a random hand (30) | 100% | 27% |

A rule answer counts as right when it has every number in the wiki's rule. The best play is checked against the play solver, so that row shows whether the model reports the solver's result, not whether the solver is right. The solver has its own hand-checked cases in `tests/test_play_solver.py`.

## Finding strategy guides

The guides and card notes come from the Balatro Wiki, a mechanics table and a set of written strategy guides.

1. The question decides how much to take from cards and how much from guides.
2. Vector search (`all-MiniLM-L6-v2`) and BM25 each rank the notes, and the two lists are merged with reciprocal rank fusion.
3. A cross-encoder scores the top 20 again and the best few go to the model.

## Run it yourself

You need Python 3.11, Node 22 and an [OpenRouter](https://openrouter.ai/settings/keys) key.

```bash
git clone https://github.com/nicovalerian/balatro-coach.git
cd balatro-coach
cp .env.example .env          # set MODEL_ACCESS_KEY

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_models.py    # local card detector
python scripts/build_index.py        # search index from the wiki and the guides
python scripts/build_joker_art.py    # joker pictures, about a minute
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

After the three scripts have run once, `docker-compose up` starts both parts instead.

The joker pictures belong to the game's makers, so they are downloaded to your machine and aren't in this repository. Without them the vision model names the jokers itself, which it does badly.

<details>
<summary>Settings</summary>

See `.env.example`. Main settings:

- `MODEL_ACCESS_KEY` (required)
- `INFERENCE_BASE_URL` (default: `https://openrouter.ai/api/v1`)
- `MODEL` (default: `meta/muse-ember-1.1`)
- `MODEL_FALLBACKS` (default: `openai/gpt-6-luna,anthropic/claude-haiku-5.5`)
- `CHAT_HISTORY_MAX_TURNS` (default: `12`, per-session memory window)
- `VISION_MODELS` (default: `meta/muse-ember-1.1,qwen/qwen3.5-flash-02-23`; read everything on a screenshot, tried in order. Set it empty to use only the local detector, which misses overlapping cards and most joker names)
- `SYNERGY_MODEL` (default: `meta/muse-ember-1.1`)
- `RERANK_MODEL` (default: `cross-encoder/ms-marco-MiniLM-L-6-v2`; set empty to disable reranking)
- `RERANKER_CANDIDATES` (default: `20`; candidates fetched before reranking)

</details>

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest tests/
```

They cover scoring, the play solver, the card rules, the screenshot reader and search quality on a fixed set of questions. None of them calls a model. Add `--run-slow` to compare search with and without the cross-encoder, which downloads about 86 MB.

## Where things are

| Folder | What is in it |
|---|---|
| `backend/app/cv` | Reading screenshots: vision model, joker matching, local detector |
| `backend/app/game` | The rules table and looking up cards in it |
| `backend/app/llm` | Play solver, hand evaluation and the coach's prompt |
| `backend/app/rag` | Building and searching the index |
| `backend/evals` | The accuracy tests above |
| `frontend/src` | React and Vite app |

Built with FastAPI, ChromaDB, OpenCV, RapidOCR and React. Hosted on Vercel: the frontend as a static site, the backend as a container.

This is a fan project, not connected to LocalThunk or Playstack. The card art is openly licensed; credits are in [CREDITS.md](frontend/src/assets/cards/CREDITS.md).
