"""Per-model reasoning settings for DigitalOcean serverless inference."""

# Thinking counts against the token limit and can use all of it, leaving the answer empty,
# so it is off or low where the model allows it. Other models get no setting, since some
# reject it.
_REASONING_EFFORT = {
    "deepseek-v4.1-flash": "none",
    "glm-5.3-flash": "none",
    "openai-gpt-oss-120b": "low",
}


def reasoning_options(model_name: str) -> dict:
    effort = _REASONING_EFFORT.get(model_name)
    return {"reasoning_effort": effort} if effort else {}
