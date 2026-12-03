"""Chat model construction for the agent.

The endpoint is an OpenAI-compatible gateway. Defaults match the local
development proxy, but everything is overridable through the environment so no
secret or machine-specific URL is committed.
"""

from __future__ import annotations

import os

from langchain_openai import ChatOpenAI

DEFAULT_BASE_URL = "http://localhost:20128/v1"
DEFAULT_MODEL = "groq/openai/gpt-oss-120b"
MAX_TOKENS = 1500


def build_model() -> ChatOpenAI:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Export it before running the agent, "
            "for example: $env:OPENAI_API_KEY=\"...\""
        )
    return ChatOpenAI(
        base_url=os.environ.get("OPENAI_BASE_URL", DEFAULT_BASE_URL),
        model=os.environ.get("OPENAI_MODEL", DEFAULT_MODEL),
        api_key=api_key,
        temperature=0,
        max_tokens=MAX_TOKENS,
        # Tools update state (selected product, seen ids, shortlist). Sequential
        # calls make each tool see the previous tool's update.
        model_kwargs={"parallel_tool_calls": False},
    )
