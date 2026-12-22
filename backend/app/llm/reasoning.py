"""Per-model reasoning settings, in OpenRouter's request format."""

# A little thinking lets the coach settle the play and the score before it writes; without it,
# answers contradicted themselves. Thinking counts against the token limit (MAX_OUTPUT_TOKENS),
# so the limit leaves room for both. Other models get no setting, since some reject it.
_THINKING_LOW = {
    "anthropic/claude-haiku-5.5",
    "openai/gpt-6-luna",
    "deepseek/deepseek-v4.1-flash-1214",
}


# These refuse to turn thinking off, so they get the least there is.
_THINKING_MINIMAL = {"google/gemini-4-hydrogen"}


def reasoning_options(model_name: str) -> dict:
    if model_name in _THINKING_MINIMAL:
        return {"reasoning": {"effort": "minimal"}}
    return {"reasoning": {"effort": "low"}} if model_name in _THINKING_LOW else {}
