from __future__ import annotations

import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent.middleware import ClarificationGuardMiddleware


def tool_result(status: str) -> ToolMessage:
    return ToolMessage(content=json.dumps({"status": status}), tool_call_id="call-1")


def test_pending_clarification_is_detected():
    messages = [
        HumanMessage("find a cable gland"),
        AIMessage("", tool_calls=[]),
        tool_result("needs_clarification"),
    ]
    assert ClarificationGuardMiddleware._clarification_pending(messages) is True


def test_new_user_turn_clears_the_guard():
    messages = [
        tool_result("needs_clarification"),
        HumanMessage("the brass one"),
    ]
    assert ClarificationGuardMiddleware._clarification_pending(messages) is False


def test_other_tool_status_does_not_block():
    messages = [tool_result("selected")]
    assert ClarificationGuardMiddleware._clarification_pending(messages) is False


def test_malformed_tool_result_does_not_block():
    messages = [ToolMessage(content="not json", tool_call_id="call-1")]
    assert ClarificationGuardMiddleware._clarification_pending(messages) is False
