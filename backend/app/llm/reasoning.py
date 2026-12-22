"""Per-model reasoning settings, in OpenRouter's request format."""

# A little thinking lets the coach settle the advice before it writes. It counts against the token
# limit (MAX_OUTPUT_TOKENS), so the limit leaves room for both. Models not listed here get no
# setting, since some reject it.
_CHAT = {
    "meta/muse-ember-1.1": {"effort": "low"},
    "openai/gpt-6-luna": {"effort": "low"},
    "anthropic/claude-haiku-5.5": {"effort": "low"},
}

# Reading a screenshot needs no thinking. The first refuses to turn it off, so it gets the least.
_VISION = {
    "meta/muse-ember-1.1": {"effort": "minimal"},
    "qwen/qwen3.5-flash-02-23": {"enabled": False},
}


def reasoning_options(model_name: str, vision: bool = False) -> dict:
    options = (_VISION if vision else _CHAT).get(model_name)
    return {"reasoning": options} if options else {}
