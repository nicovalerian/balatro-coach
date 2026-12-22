"""Per-model reasoning settings, in OpenRouter's request format."""

# Thinking counts against the token limit and can use all of it, leaving the answer empty,
# so it is off for the default models. Other models get no setting, since some reject it.
_THINKING_OFF = {
    "anthropic/claude-haiku-5.5",
    "openai/gpt-6-luna",
    "deepseek/deepseek-v4.1-flash-1214",
}


def reasoning_options(model_name: str) -> dict:
    return {"reasoning": {"effort": "none"}} if model_name in _THINKING_OFF else {}
