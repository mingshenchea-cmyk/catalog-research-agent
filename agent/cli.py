"""Interactive CLI for the catalog agent.

The agent is invoked with ``ainvoke`` because ``search_products`` is async.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid

from langchain_core.messages import HumanMessage


def _final_text(result: dict) -> str:
    for message in reversed(result.get("messages", [])):
        if getattr(message, "type", "") == "ai" and message.content:
            return message.content if isinstance(message.content, str) else str(message.content)
    return "(no response)"


async def _run(args: argparse.Namespace) -> None:
    try:
        from agent.graph import build_agent
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1)

    agent = build_agent()
    thread = {"configurable": {"thread_id": args.thread or str(uuid.uuid4())}}

    if args.query:
        result = await agent.ainvoke({"messages": [HumanMessage(args.query)]}, thread)
        print(_final_text(result))
        return

    print("Catalog agent ready. Ctrl+C to quit.")
    while True:
        try:
            user = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not user:
            continue
        result = await agent.ainvoke({"messages": [HumanMessage(user)]}, thread)
        print(f"\nagent> {_final_text(result)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Product catalog research agent")
    parser.add_argument("--query", help="run one query and exit")
    parser.add_argument("--thread", default=None, help="conversation id for multi-turn state")
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
