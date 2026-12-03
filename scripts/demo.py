"""Run the three demo scenarios and print a transcript.

Usage:
    python scripts/demo.py            # all scenarios
    python scripts/demo.py ambiguous  # one scenario
    python scripts/demo.py --out demo/transcripts.md

The output is the demo transcript. It needs OPENAI_API_KEY.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from langchain_core.messages import HumanMessage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCENARIOS = {
    "ambiguous": [
        "find cable gland pg16",
        "the brass one",
        "show my shortlist",
    ],
    "multiturn": [
        "add 5 of FST-HB-M12X50 and 3 of wd40",
        "add 2 more of the hex bolt",
        "show my shortlist",
    ],
    "error": [
        "add 0 of FST-HB-M12X50",
        "add 2 of P-9999",
    ],
}

LINES: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    LINES.append(text)


def _last_ai(result: dict) -> str:
    for message in reversed(result.get("messages", [])):
        if getattr(message, "type", "") == "ai" and message.content:
            return message.content if isinstance(message.content, str) else str(message.content)
    return "(no response)"


async def run(name: str) -> None:
    from agent.graph import build_agent

    agent = build_agent()
    config = {"configurable": {"thread_id": f"demo-{name}"}}
    emit(f"\n## {name}\n")
    for text in SCENARIOS[name]:
        result = await agent.ainvoke({"messages": [HumanMessage(text)]}, config)
        emit(f"**User:** {text}\n")
        emit(f"**Agent:** {_last_ai(result)}\n")
    state = agent.get_state(config).values
    if state.get("shortlist"):
        emit(f"State shortlist: `{json.dumps(state['shortlist'], ensure_ascii=False)}`\n")
    if state.get("selected_product"):
        emit(f"State selected: `{state['selected_product']['id']}`\n")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", nargs="?", choices=[*SCENARIOS, "all"], default="all")
    parser.add_argument("--out", help="write the transcript to this Markdown file")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    for name in names:
        await run(name)

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(LINES), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
