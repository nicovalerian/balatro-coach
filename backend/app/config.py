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
    model: str = "anthropic/claude-haiku-5.5"
    model_fallbacks: str = "openai/gpt-6-luna,deepseek/deepseek-v4.1-flash-1214"
    synergy_model: str = "anthropic/claude-haiku-5.5"
    stream_chunk_timeout: int = 60  # seconds; OpenAI client read timeout per chunk

    # CV
    entities_model_path: Path = ROOT / "models" / "entities.onnx"
    ui_model_path: Path = ROOT / "models" / "ui.onnx"
    cv_confidence_threshold: float = 0.6  # below this → ask user to clarify

    # RAG
    chroma_persist_dir: Path = ROOT / "data" / "chroma"
    embed_model: str = "all-MiniLM-L6-v2"
    retrieval_top_k: int = 10  # more chunks after paragraph-level re-index
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_candidates: int = 20  # candidates fetched before reranking

    # LLM
    max_output_tokens: int = 4096  # thinking included
    chat_history_max_turns: int = 12
    # Read the cards and jokers in a screenshot, tried in order. The first names jokers far more
    # reliably than the chat models do; the second is a cheap stand-in when it is down.
    vision_models: str = "google/gemini-4-hydrogen,openai/gpt-6-luna"
    vision_timeout: int = 25  # seconds per model
    stream: bool = True

settings = Settings()
