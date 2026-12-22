from pydantic import ConfigDict
from pydantic_settings import BaseSettings
from pathlib import Path

ROOT = Path(__file__).parent.parent


class Settings(BaseSettings):
    model_config = ConfigDict(
        env_file=str(ROOT.parent / ".env"),
        env_file_encoding="utf-8",
        protected_namespaces=(),
    )

    model_access_key: str
    inference_base_url: str = "https://openrouter.ai/api/v1"
    model: str = "meta/muse-ember-1.1"
    model_fallbacks: str = "openai/gpt-6-luna,anthropic/claude-haiku-5.5"
    synergy_model: str = "meta/muse-ember-1.1"
    stream_chunk_timeout: int = 60  # seconds; OpenAI client read timeout per chunk

    # CV
    entities_model_path: Path = ROOT / "models" / "entities.onnx"
    ui_model_path: Path = ROOT / "models" / "ui.onnx"
    cv_confidence_threshold: float = 0.6  # below this → ask user to clarify

    # RAG
    chroma_persist_dir: Path = ROOT / "data" / "chroma"
    embed_model: str = "all-MiniLM-L6-v2"
    retrieval_top_k: int = 6
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_candidates: int = 20  # candidates fetched before reranking

    # LLM
    max_output_tokens: int = 4096  # thinking included
    chat_history_max_turns: int = 12
    # Read the cards and jokers in a screenshot, tried in order. Jokers are then named by their
    # art (cv/joker_art.py), so a cheap model that reads playing cards well is enough.
    vision_models: str = "meta/muse-ember-1.1,qwen/qwen3.5-flash-02-23"
    vision_timeout: int = 25  # seconds per model
    stream: bool = True

settings = Settings()
