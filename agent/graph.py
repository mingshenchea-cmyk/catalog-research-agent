"""Agent assembly."""

from __future__ import annotations

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

from agent.middleware import ClarificationGuardMiddleware, TurnBudgetMiddleware
from agent.model import build_model
from agent.prompts import SYSTEM_PROMPT
from agent.state import AgentState
from agent.tools import TOOLS


def build_agent(checkpointer=None):
    """Build the catalog agent. One function, one place to see the wiring."""
    return create_agent(
        model=build_model(),
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT,
        middleware=[TurnBudgetMiddleware(), ClarificationGuardMiddleware()],
        state_schema=AgentState,
        checkpointer=checkpointer or InMemorySaver(),
    )
