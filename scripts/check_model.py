"""Smoke test for the local OpenAI-compatible endpoint."""

from __future__ import annotations

import os
import sys

from langchain_core.messages import HumanMessage


def main() -> None:
    try:
        from agent.model import build_model
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1)

    model = build_model()
    reply = model.invoke([HumanMessage("Reply with exactly: OK")])
    print("endpoint:", os.environ.get("OPENAI_BASE_URL", "default"))
    print("model:", os.environ.get("OPENAI_MODEL", "default"))
    print("reply:", repr(reply.content))
    if not reply.content:
        print("warning: empty content. Raise max_tokens or check the reasoning output.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
