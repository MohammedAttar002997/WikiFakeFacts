"""Which OpenAI model does what, in one place. OpenAI retires models a few months after announcing it, and a retired one
fails every call: check https://platform.openai.com/docs/deprecations now and then. Each can be changed with an
environment variable (OPENAI_QUIZ_MODEL and so on; see README.md) without touching the code."""

DEFAULT_MODEL = "gpt-6-luna"

# How long the model thinks before it answers. Compared on December 27, 2026: "none" got more topic ratings wrong,
# and "medium" (OpenAI's default) took 20 s per quiz instead of 13 s without making better ones
REASONING_EFFORT = "low"


def reasoning(model):
    """The extra argument for a call to `model`; older models without a thinking step refuse it."""
    return {"reasoning_effort": REASONING_EFFORT} if model.startswith(("gpt-5", "gpt-6")) else {}
