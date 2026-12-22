"""
FastAPI application entry point.

Endpoints:
  POST /api/analyze   – CV only: parse screenshot → game state JSON
  POST /api/chat      – Full pipeline: CV + RAG + LLM, SSE stream
  GET  /api/health    – Liveness check
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import math
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openai import APIError, AuthenticationError, RateLimitError
from PIL import Image

from .config import settings
from .cv.vision_read import state_from_reading

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Lazy singletons ───────────────────────────────────────────────────────────

_detector = None
_extractor = None
_retriever = None
_coach = None
MAX_CHAT_IMAGES = 3
MAX_GAME_STATE_CHARS = 20_000

MAX_MESSAGE_CHARS = 2_000

# Every question costs money, so each visitor gets a limited number, and so does the whole site.
# Counts live in memory, so a restart clears them and each instance keeps its own. The spending
# limit on the API key is the hard cap.
VISITOR_LIMITS = ((20, 600), (60, 86_400))  # (questions, seconds)
SITE_LIMIT = (600, 86_400)
_hits: dict[str, list[float]] = {}
_site_hits: list[float] = []


def _wait_for(times: list[float], limit: int, window: int, now: float) -> int:
    """Seconds until there is room for one more, or 0. Times are oldest first."""
    if len(times) < limit:
        return 0
    return max(0, math.ceil(times[-limit] + window - now))


def _rate_limit_wait(ip: str) -> int:
    """Counts one question. Returns the seconds until this visitor may ask again, or 0."""
    now = time.monotonic()
    longest = max(window for _, window in VISITOR_LIMITS)
    mine = [t for t in _hits.get(ip, []) if now - t < longest]
    _site_hits[:] = [t for t in _site_hits if now - t < SITE_LIMIT[1]]
    wait = max(
        _wait_for(_site_hits, *SITE_LIMIT, now),
        *(_wait_for(mine, limit, window, now) for limit, window in VISITOR_LIMITS),
    )
    if wait:
        return wait
    _hits[ip] = [*mine, now]
    _site_hits.append(now)
    if len(_hits) > 5000:
        for key in [k for k, v in _hits.items() if now - v[-1] >= longest]:
            del _hits[key]
    return 0


def _limit_visitor(request: Request) -> None:
    # Vercel sets this header itself, so a visitor can't make one up there.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    wait = _rate_limit_wait(forwarded or (request.client.host if request.client else "unknown"))
    if wait:
        raise HTTPException(429, "Too many questions.", headers={"Retry-After": str(wait)})


def _parse_history(raw_history: str | None) -> list[dict[str, str]]:
    if not raw_history:
        return []
    try:
        payload = json.loads(raw_history)
    except json.JSONDecodeError:
        logger.warning("Invalid history payload: not valid JSON")
        return []
    if not isinstance(payload, list):
        logger.warning("Invalid history payload: expected list")
        return []

    validated: list[dict[str, str]] = []
    max_items = max(0, settings.chat_history_max_turns * 2)
    for item in payload[-max_items:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"}:
            continue
        if not isinstance(content, str):
            continue
        text = content.strip()
        if not text:
            continue
        validated.append({"role": role, "content": text[:4000]})
    return validated


def _format_stream_error(exc: Exception) -> str:
    msg = str(exc)
    if "not available for your subscription tier" in msg.lower():
        return (
            "Your current MODEL is not available for this API key tier. "
            "Set a model your key can access in `.env` (for example via `MODEL=...`) and retry."
        )
    if isinstance(exc, AuthenticationError):
        return (
            "Authentication failed for the configured model/API key. "
            "Please verify MODEL_ACCESS_KEY and MODEL in `.env`."
        )
    if isinstance(exc, RateLimitError):
        return "The model provider rate-limited this request. Please retry in a moment."
    if isinstance(exc, APIError):
        return "Model provider returned an API error. Please retry shortly."
    return f"Coaching request failed: {msg}"


async def _read_image_uploads(
    uploads: list[UploadFile] | None,
    *,
    max_files: int,
) -> list[dict[str, object]]:
    items = [upload for upload in (uploads or []) if upload is not None]
    if len(items) > max_files:
        raise HTTPException(400, f"Up to {max_files} screenshots are allowed per request.")

    parsed: list[dict[str, object]] = []
    for upload in items:
        if upload.content_type and not upload.content_type.startswith("image/"):
            raise HTTPException(400, "Only image uploads are supported.")

        data = await upload.read()
        if not data:
            raise HTTPException(400, "Uploaded image was empty.")

        try:
            image = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as exc:
            raise HTTPException(400, f"Invalid image file: {upload.filename or 'upload'}") from exc

        parsed.append({"bytes": data, "image": image, "filename": upload.filename or "upload"})

    return parsed


def _pick_primary_state(states: list[dict]) -> tuple[dict | None, list[dict]]:
    if not states:
        return None, []

    def confidence_value(item: dict) -> float:
        confidence = item.get("confidence")
        if isinstance(confidence, (int, float)):
            return float(confidence)
        return 0.0

    best_index = max(range(len(states)), key=lambda index: confidence_value(states[index]))
    primary = states[best_index]
    remaining = [state for index, state in enumerate(states) if index != best_index]
    return primary, remaining


def _has_reading(state: dict) -> bool:
    return state.get("screen_type") != "unknown" or any(
        state.get(key) for key in ("hand", "jokers", "resources", "ante", "blind", "shop")
    )


def _read_screenshots(uploads: list[dict]) -> tuple[list[dict], list[str]]:
    """The run shown in each upload, and what went wrong with any that couldn't be read.

    The vision model reads a screenshot in about two seconds. The local detector takes several
    times longer and misses overlapping cards, so it only steps in when no model answers.
    """
    readings = _get_coach().read_screenshots([item["image"] for item in uploads])
    states: list[dict] = []
    errors: list[str] = []
    for item, reading in zip(uploads, readings):
        if reading:
            states.append(state_from_reading(reading))
            continue
        try:
            states.append(_get_extractor().extract(item["image"]).to_dict())
        except Exception as exc:
            logger.warning("Reading %s failed: %s", item["filename"], exc)
            errors.append(f"{item['filename']}: {exc}")
            states.append({"screen_type": "unknown", "low_confidence": True})
    return states, errors


def _parse_game_state(raw: str | None) -> dict | None:
    """The run the client already has, without the parts of it the coach doesn't need."""
    if not raw or len(raw) > MAX_GAME_STATE_CHARS:
        return None
    try:
        state = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(state, dict):
        return None
    for key in ("hand", "jokers", "consumables"):
        if not isinstance(state.get(key), list) or not all(isinstance(x, dict) for x in state[key]):
            state[key] = []
    for key in ("score", "resources", "blind", "shop"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    state.pop("sidebar", None)
    return state if _has_reading(state) else None


def _build_hand_settings() -> list[dict[str, int | str]]:
    from .llm.hand_eval import HAND_BASE, HAND_PRIORITY, compute_hand_stats

    ordered_names = sorted(
        [name for name in HAND_BASE.keys() if name != "Royal Flush"],
        key=lambda name: HAND_PRIORITY[name],
        reverse=True,
    )
    return [
        {
            "name": name,
            "level": 1,
            "times_played": 0,
            "chips": compute_hand_stats(name, 1)[0],
            "mult": compute_hand_stats(name, 1)[1],
        }
        for name in ordered_names
    ]


def _parse_hand_settings(raw: str | None) -> list[dict] | None:
    """Parse and validate a JSON hand_settings form field from the client."""
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Invalid hand_settings payload: not valid JSON")
        return None
    if not isinstance(payload, list):
        logger.warning("Invalid hand_settings payload: expected list")
        return None

    from .llm.hand_eval import HAND_BASE, compute_hand_stats

    validated: list[dict] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        level = item.get("level")
        times_played = item.get("times_played")
        if not isinstance(name, str) or name not in HAND_BASE:
            continue
        if not isinstance(level, int) or level < 1:
            continue
        if not isinstance(times_played, int) or times_played < 0:
            continue
        chips, mult = compute_hand_stats(name, level)
        validated.append({
            "name": name,
            "level": level,
            "times_played": times_played,
            "chips": chips,
            "mult": mult,
        })
    return validated if validated else None


def _build_run_brief(state: dict | None) -> dict[str, list[str]]:
    if not state:
        return {
            "reminders": [
                "Upload a screenshot to refresh this panel.",
                "Ask one tactical question at a time.",
                "Prioritize the next blind before greedier scaling.",
            ],
            "synergy_targets": [
                "Retriggers for played cards",
                "Right-side xMult finishers",
                "Economy jokers that fund rerolls",
            ],
        }

    reminders: list[str] = []
    synergy_targets: list[str] = []

    score = state.get("score", {}) or {}
    blind = state.get("blind", {}) or {}
    current_score = score.get("current")
    blind_target = blind.get("target")
    if isinstance(current_score, int) and isinstance(blind_target, int):
        gap = blind_target - current_score
        if gap > 0:
            reminders.append(f"Need {gap:,} more chips to clear the shown blind.")
        else:
            reminders.append("Current score already covers the shown blind.")

    resources = state.get("resources", {}) or {}
    hands = resources.get("hands")
    discards = resources.get("discards")
    if hands is not None or discards is not None:
        reminders.append(
            f"{hands if hands is not None else '?'} hands and {discards if discards is not None else '?'} discards remain."
        )

    money = resources.get("money")
    if isinstance(money, int):
        if money >= 25:
            reminders.append("Interest cap is live. Spend only if it clearly improves the run.")
        elif money >= 20:
            reminders.append("One clean shop can push you to max interest.")
        else:
            reminders.append("Economy is still fragile. Avoid rerolls unless the blind demands it.")

    joker_names = [
        (joker.get("name") or "").strip()
        for joker in state.get("jokers", [])
        if isinstance(joker, dict)
    ]
    joker_names = [name for name in joker_names if name]
    joker_text = " ".join(name.lower() for name in joker_names)

    if joker_names:
        reminders.append(f"Current jokers: {', '.join(joker_names[:4])}.")

    if any(token in joker_text for token in ("blueprint", "brainstorm", "mime", "baron")):
        synergy_targets.append("Look for the strongest scorer you can copy or retrigger.")
    if any(token in joker_text for token in ("sock", "buskin", "photograph", "scary face", "smiley")):
        synergy_targets.append("Face-card payoff is live. Retriggers and face support go up in value.")
    if any(token in joker_text for token in ("arrowhead", "bloodstone", "onyx", "idol", "ancient")):
        synergy_targets.append("Suit-fixing cards and deck smoothing fit this joker package.")
    if any(token in joker_text for token in ("fibonacci", "hack", "wee", "walkie", "odd todd", "even steven")):
        synergy_targets.append("Rank-focused support and retriggers fit the current shell.")
    if any(token in joker_text for token in ("bull", "bootstraps", "rocket", "cloud 9", "delayed gratification")):
        synergy_targets.append("Economy scaling matters here. Prioritize money-preserving lines.")

    hand = state.get("hand", []) or []
    suits = [card.get("suit") for card in hand if isinstance(card, dict)]
    if len(suits) >= 4 and len(set(suits)) <= 2:
        synergy_targets.append("Your hand already leans toward suit concentration. Flush support is more live.")

    defaults = [
        "Retriggers for scored cards",
        "Right-side xMult finishers",
        "Economy jokers that fund better shops",
    ]
    for item in defaults:
        if item not in synergy_targets:
            synergy_targets.append(item)

    if not reminders:
        screen = state.get("screen_type", "unknown")
        if screen == "unknown":
            reminders.append("Screen type unclear — describe your situation and ask your question.")
        else:
            reminders.append("No resource data extracted. Describe your situation for tailored advice.")

    return {
        "reminders": reminders[:4],
        "synergy_targets": synergy_targets[:3],
    }


def _decorate_game_state(state: dict | None) -> dict | None:
    if not state:
        return None

    decorated = dict(state)
    decorated["sidebar"] = {
        **_build_run_brief(state),
        "hand_settings": _build_hand_settings(),
    }
    return decorated


def _get_detector():
    global _detector
    if _detector is None:
        from .cv.detector import BalatroDetector
        _detector = BalatroDetector(
            settings.entities_model_path,
            settings.ui_model_path,
            conf_threshold=0.25,
        )
    return _detector


def _get_extractor():
    global _extractor
    if _extractor is None:
        from .cv.extractor import StateExtractor
        _extractor = StateExtractor(
            _get_detector(),
            conf_threshold=settings.cv_confidence_threshold,
        )
    return _extractor


def _get_retriever():
    global _retriever
    if _retriever is None:
        from .rag.retriever import RAGRetriever
        _retriever = RAGRetriever(
            persist_dir=settings.chroma_persist_dir,
            embed_model=settings.embed_model,
            rerank_model=settings.rerank_model or None,
            reranker_candidates=settings.reranker_candidates,
        )
    return _retriever


def _get_coach():
    global _coach
    if _coach is None:
        from .llm.coach import BalatroCoach
        _coach = BalatroCoach(_get_retriever())
    return _coach


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm up retriever on startup (loads sentence-transformers model)
    logger.info("Loading RAG retriever...")
    _get_retriever()
    logger.info("Ready.")
    yield


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(title="Balatro Coach API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "model": settings.model}


@app.post("/api/analyze")
async def analyze_screenshot(request: Request, file: UploadFile = File(...)):
    """CV only: returns game state JSON for debugging / display."""
    _limit_visitor(request)
    uploads = await _read_image_uploads([file], max_files=1)
    image = uploads[0]["image"]

    try:
        state = _get_extractor().extract(image)
        return state.to_dict()
    except FileNotFoundError as e:
        raise HTTPException(503, f"CV models not loaded: {e}")
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.post("/api/chat")
async def chat(
    request: Request,
    message: str = Form(...),
    history: str | None = Form(default=None),
    files: list[UploadFile] | None = File(default=None),
    hand_settings: str | None = Form(default=None),
    game_state_json: str | None = Form(default=None, alias="game_state"),
):
    """
    Full coaching pipeline. Returns SSE stream of text chunks.
    Accepts optional screenshot upload alongside the text message. Without one, game_state is
    the run from an earlier screenshot, so follow-up questions keep it.
    """
    _limit_visitor(request)
    if len(message) > MAX_MESSAGE_CHARS:
        raise HTTPException(400, f"Questions can be up to {MAX_MESSAGE_CHARS:,} characters.")

    image_bytes_list: list[bytes] = []
    chat_history = _parse_history(history)
    parsed_hand_settings = _parse_hand_settings(hand_settings)

    uploads = await _read_image_uploads(files, max_files=MAX_CHAT_IMAGES)
    image_bytes_list = [item["bytes"] for item in uploads]

    known_state = None if uploads else _parse_game_state(game_state_json)

    def pick(states: list[dict]) -> tuple[dict | None, list[dict]]:
        primary, others = _pick_primary_state([s for s in states if _has_reading(s)])
        return _decorate_game_state(primary), [d for d in map(_decorate_game_state, others) if d]

    async def event_stream() -> AsyncIterator[str]:
        game_state, additional_game_states, cv_errors = known_state, [], []
        if uploads:
            states, cv_errors = await asyncio.to_thread(_read_screenshots, uploads)
            game_state, additional_game_states = pick(states)
            if game_state:
                yield f"data: {json.dumps({'type': 'state', 'data': game_state})}\n\n"
        low_confidence = bool(game_state and game_state.get("low_confidence"))
        cv_failure_reason = " | ".join(cv_errors[:3]) if cv_errors and not game_state else None

        # Then: stream LLM response
        async for event in _stream_coach(
            message,
            chat_history,
            game_state,
            additional_game_states,
            image_bytes_list,
            low_confidence,
            cv_failure_reason,
            parsed_hand_settings,
        ):
            payload = json.dumps(event)
            yield f"data: {payload}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _stream_coach(
    message: str,
    history: list[dict[str, str]],
    game_state: dict | None,
    additional_game_states: list[dict],
    image_bytes_list: list[bytes],
    low_confidence: bool,
    cv_failure_reason: str | None,
    hand_settings: list[dict] | None,
) -> AsyncIterator[dict]:
    """Run coach.stream_response in a thread pool (sync inference SDK)."""
    coach = _get_coach()
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    def _run():
        import asyncio as _asyncio
        # new_loop created before try so finally can always close it
        new_loop = _asyncio.new_event_loop()
        try:
            # gen creation is inside try so any initialisation error is caught
            gen = coach.stream_response(
                message,
                history=history,
                game_state=game_state,
                additional_game_states=additional_game_states,
                image_bytes_list=image_bytes_list,
                low_confidence=low_confidence,
                cv_failure_reason=cv_failure_reason,
                hand_settings=hand_settings,
            )

            async def _collect():
                async for chunk in gen:
                    loop.call_soon_threadsafe(queue.put_nowait, {"type": "text", "data": chunk})
                loop.call_soon_threadsafe(queue.put_nowait, None)

            new_loop.run_until_complete(_collect())
        except Exception as exc:
            logger.warning("Coach stream failed: %s", exc)
            loop.call_soon_threadsafe(
                queue.put_nowait,
                {"type": "error", "data": _format_stream_error(exc)},
            )
            loop.call_soon_threadsafe(queue.put_nowait, None)
        finally:
            new_loop.close()

    import concurrent.futures
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    loop.run_in_executor(executor, _run)
    # Let the worker thread exit once this request's stream ends, instead of one idle
    # thread piling up per request.
    executor.shutdown(wait=False)

    while True:
        try:
            event = await asyncio.wait_for(queue.get(), timeout=120.0)
        except asyncio.TimeoutError:
            logger.warning("Coach stream timed out waiting for next chunk")
            yield {"type": "error", "data": "Response timed out. Please try again."}
            break
        if event is None:
            break
        yield event
