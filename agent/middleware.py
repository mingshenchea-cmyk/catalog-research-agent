"""Middleware wrapping the model call."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import ToolMessage

logger = logging.getLogger(__name__)

MAX_TOKENS = 1500


class TurnBudgetMiddleware(AgentMiddleware):
    """Log each model call and guarantee the reasoning model has output budget.

    The configured model spends tokens on hidden reasoning before it emits
    content. With a small budget it returns an empty final answer, so the
    middleware enforces a floor on every call.
    """

    name = "turn_budget"

    def _prepare(self, request: ModelRequest) -> ModelRequest:
        settings = dict(request.model_settings or {})
        settings["max_tokens"] = max(int(settings.get("max_tokens", 0) or 0), MAX_TOKENS)
        logger.info(
            "model call: %d messages, %d tools, max_tokens=%d",
            len(request.messages),
            len(request.tools),
            settings["max_tokens"],
        )
        return request.override(model_settings=settings)

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> Any:
        return handler(self._prepare(request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Any],
    ) -> Any:
        return await handler(self._prepare(request))


class ClarificationGuardMiddleware(AgentMiddleware):
    """While a clarification is pending, hide tools that need a resolved product.

    ``search_products`` owns the question. Until the user answers it, the model
    may look up details, search again, or view the shortlist, but it cannot add
    an unresolved product to the shortlist.
    """

    name = "clarification_guard"
    blocked = {"add_to_shortlist"}

    def _prepare(self, request: ModelRequest) -> ModelRequest:
        if not self._clarification_pending(request.messages):
            return request
        tools = [tool for tool in request.tools if self._tool_name(tool) not in self.blocked]
        return request.override(tools=tools)

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> Any:
        return handler(self._prepare(request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Any],
    ) -> Any:
        return await handler(self._prepare(request))

    @staticmethod
    def _tool_name(tool: Any) -> str:
        return getattr(tool, "name", "") or (tool.get("name", "") if isinstance(tool, dict) else "")

    @staticmethod
    def _clarification_pending(messages: list[Any]) -> bool:
        for message in reversed(messages):
            if isinstance(message, ToolMessage):
                try:
                    payload = json.loads(message.content)
                except (TypeError, ValueError):
                    return False
                return isinstance(payload, dict) and payload.get("status") == "needs_clarification"
            if getattr(message, "type", "") == "human":
                return False
        return False
