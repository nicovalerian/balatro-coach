# 🃏 Balatro Coach

AI coaching for [Balatro](https://www.playbalatro.com/): upload a screenshot, extract game state with CV, retrieve strategy context with RAG, and stream actionable advice.

---

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + Vite |
| Backend | FastAPI + uvicorn |
| CV | YOLO11n ONNX + RapidOCR |
| Retrieval | ChromaDB + BM25 (RRF merge) + cross-encoder reranker |
| LLM | OpenRouter (`/v1/chat/completions`) |
| CI/CD | GitHub Actions |
| Hosting | Docker Compose locally, Vercel (`vercel.json`: Vite frontend, FastAPI container) |

---

## Quick start

### 1) Clone and configure

```bash
git clone https://github.com/nicovalerian/balatro-coach.git
cd balatro-coach
cp .env.example .env
# Edit .env and set MODEL_ACCESS_KEY
```

`MODEL_ACCESS_KEY` is your OpenRouter API key.

### 2) Backend setup

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_models.py
```

### 3) Build RAG index

```bash
# Wiki corpus only
python scripts/build_index.py

# Include generated synergy notes (uses inference credits)
python scripts/build_index.py --synergies
```

Then download the joker pictures used to recognise jokers in screenshots (about a minute):

```bash
python scripts/build_joker_art.py
```

The pictures come from the community wiki and belong to the game's makers, so they stay on your
machine and are not in this repository. Without them the vision model names the jokers itself,
which it does badly.

### 4) Run with Docker Compose

```bash
cd ..
docker-compose up
```

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- Health: `http://localhost:8000/api/health`

### 5) Run without Docker

```bash
# Terminal 1
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2
cd frontend
npm install && npm run dev
```

---

## Environment variables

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

---

## How a screenshot is read

1. A vision model reads the cards, blind, target, money, shop and consumables in about two seconds.
2. `cv/joker_art.py` names the jokers, and the jokers and voucher in the shop, by matching their pictures.
3. If no vision model answers, the local YOLO and OCR reader takes over. It is slower and misses
   overlapping cards.
4. `llm/play_solver.py` tries every play and works out the best one and its exact score.
5. `game/rules.py` adds the exact rule of every card named in the question or on the screen. The table (`game/rules.json`) holds all 150 jokers and every Tarot, Planet, Spectral, voucher, tag, blind, deck, stake, enhancement, seal, edition, sticker and booster pack. It comes from the [Balatro Wiki](https://balatrowiki.org); after a game update, run `python scripts/build_rules.py`.
6. The chat model explains that play with those rules and the guides found for it.

A screenshot doesn't show how far a joker such as Yorick or Green Joker has grown. Type it ("Yorick is at X3") and the score counts it; otherwise the answer says which jokers it left out.

On 7 test screenshots (44 playing cards, 19 jokers) this read every card and joker name; card
enhancements were 9 of 10. A screenshot question costs about $0.0006 with the default models, and
a typed one about $0.0003 (December 2026 prices).

---

## RAG sources

| Source | Type | Collection path |
|---|---|---|
| Balatro Wiki | Card-level chunks | `build_index.py` |
| Mechanics corpus (rarity/activation tags) | Card-level chunks | `build_index.py` |
| Curated strategy guides | Guide-level chunks | `build_index.py` |
| Planet card scaling tier guide | Guide-level chunks | `build_index.py` |
| Synergy corpus (LLM-generated) | Card-level chunks | `build_index.py --synergies` |

Cached JSONL lives in `backend/data/` and can be rebuilt with `--force`.

### Retrieval pipeline

Retrieval uses a three-stage approach:

1. **Adaptive fetch** — the card vs. guide collection split is weighted by query intent (joker-specific queries bias toward cards; strategy/economy queries bias toward guides).
2. **Hybrid RRF** — dense embeddings (`all-MiniLM-L6-v2`) and BM25 are merged via Reciprocal Rank Fusion.
3. **Cross-encoder rerank** — the top `RERANKER_CANDIDATES` (default 20) candidates are re-scored by `cross-encoder/ms-marco-MiniLM-L-6-v2` before the final top-K is returned. Set `RERANK_MODEL=` to disable.

---

## Testing

```bash
cd backend
pip install -r requirements-dev.txt
pytest tests/ -v -s
```

The test suite measures retrieval quality on a 10-query golden dataset (Hit@K, MRR, Precision@K) and unit-tests RRF merge, ID uniqueness, adaptive split, query formulation, context truncation, rule correction, hand evaluation, the play solver and the screenshot reader.

### Accuracy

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

To run the reranker comparison tests (downloads ~86 MB cross-encoder model):

```bash
pytest tests/ -v -s --run-slow
```

---

## Deployment (non-Railway example: Render)

This repo includes a GitHub Actions deploy job that can trigger a Render deploy hook.

1. Create your Render service(s) for backend/frontend.
2. Add backend env vars (`MODEL_ACCESS_KEY`, optional model overrides).
3. Create a deploy hook in Render.
4. Add `RENDER_DEPLOY_HOOK_URL` to GitHub Actions secrets.
5. Push to `main` to run CI and trigger deploy hook.

---

## Project structure

```text
balatro-coach/
├── backend/
│   ├── app/
│   │   ├── cv/
│   │   ├── llm/
│   │   ├── rag/
│   │   ├── config.py
│   │   └── main.py
│   ├── scripts/
│   │   ├── download_models.py
│   │   ├── build_joker_art.py
│   │   └── build_index.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_play_solver.py
│   │   ├── test_rag_eval.py
│   │   └── test_vision_and_levels.py
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── Dockerfile
├── frontend/
├── .github/workflows/ci.yml
├── docker-compose.yml
└── .env.example
```
