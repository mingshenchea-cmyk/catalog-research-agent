"""The four agent tools.

Design rules:
- every result is JSON capped at 2000 characters (``cap_json``);
- ``search_products`` owns the clarification question and auto-selection;
- ``add_to_shortlist`` only accepts ids the agent has actually seen, which
  closes the "invented product id" hole from the write-up;
- state changes travel as LangGraph ``Command`` updates with an explicit
  ``ToolMessage``, because a tool that returns a bare ``Command`` would leave
  the model with no tool result to read.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from langchain.tools import InjectedToolCallId, InjectedState, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from agent.state import add_shortlist_items
from catalog import CatalogService, ProductNotFound
from services.search import MAX_TOOL_CHARS, TUNED, HybridSearch, cap_json, preview

_service = CatalogService()
_search = HybridSearch(_service, TUNED)

MAX_QUANTITY = 10_000


def _message(payload: Any, tool_call_id: str) -> ToolMessage:
    return ToolMessage(content=cap_json(payload), tool_call_id=tool_call_id)


def _error(status: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"status": "error", "error": status, "message": message, **extra}


def _quantity(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        quantity = int(value)
    except (TypeError, ValueError):
        return None
    if quantity <= 0 or quantity > MAX_QUANTITY:
        return None
    return quantity


@tool
async def search_products(
    query: str,
    state: Annotated[dict[str, Any], InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    category: str | None = None,
) -> Command:
    """Search the catalog by free text, product code, or category.

    Returns one of three statuses: ``selected`` (one confident match, now
    stored as the current product), ``needs_clarification`` (several close
    matches, with the exact question to ask the user), or ``no_results``.
    """
    outcome = await _search.search_async(query, category=category)
    ids = outcome.product_ids()

    if outcome.status == "selected":
        product = outcome.hits[0].row
        payload = {
            "status": "selected",
            "product": preview(product),
            "confidence": round(outcome.hits[0].confidence, 3),
            "message": f"Auto-selected {product['name']} ({product['id']}).",
        }
        return Command(
            update={
                "selected_product": preview(product),
                "last_search_ids": [product["id"]],
                "messages": [_message(payload, tool_call_id)],
            }
        )

    if outcome.status == "needs_clarification":
        payload = {
            "status": "needs_clarification",
            "question": outcome.question,
            "options": outcome.compact_hits(),
            "message": "Ask the user the question verbatim and show every option.",
        }
        return Command(
            update={
                "selected_product": None,
                "last_search_ids": ids,
                "messages": [_message(payload, tool_call_id)],
            }
        )

    payload = {
        "status": "no_results",
        "message": outcome.message,
        "suggestions": _service.list_categories()[:5],
    }
    return Command(
        update={
            "selected_product": None,
            "last_search_ids": [],
            "messages": [_message(payload, tool_call_id)],
        }
    )


@tool
def get_product_details(
    product_id: str,
    state: Annotated[dict[str, Any], InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Load the full record for one product id and make it the selected product.

    Use this after the user picks one option from a clarification question.
    """
    product_id = (product_id or "").strip()
    try:
        row = _service.get_product(product_id)
    except ProductNotFound:
        payload = _error(
            "product_not_found",
            f"No product with id {product_id!r} exists. Search again and pick an id from the results.",
        )
        return Command(update={"messages": [_message(payload, tool_call_id)]})

    payload = {
        "status": "ok",
        "product": {
            **preview(row),
            "description": row.get("description") or "",
        },
        "message": f"Selected {row['name']} ({row['id']}).",
    }
    return Command(
        update={
            "selected_product": preview(row),
            "last_search_ids": [product_id],
            "messages": [_message(payload, tool_call_id)],
        }
    )


@tool
def add_to_shortlist(
    items: list[dict[str, Any]],
    state: Annotated[dict[str, Any], InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    replace: bool = False,
) -> Command:
    """Add one or more products to the shortlist in a single call.

    Each item is ``{"product_id": "P-0001", "quantity": 2}``. Quantities merge
    with existing lines. Only ids returned by a search or a details lookup are
    accepted. Set ``replace`` to true to clear the list first.
    """
    if not items:
        payload = _error("empty_items", "No items were supplied. Pass at least one product_id and quantity.")
        return Command(update={"messages": [_message(payload, tool_call_id)]})

    seen = set(state.get("last_search_ids") or [])
    updates: list[dict[str, Any]] = [{"replace": True}] if replace else []
    rejected: list[dict[str, Any]] = []

    for item in items:
        if not isinstance(item, dict):
            rejected.append({"item": item, "reason": "not an object"})
            continue
        product_id = item.get("product_id") or item.get("id") or ""
        quantity = _quantity(item.get("quantity", 1))
        if not product_id:
            rejected.append({"item": item, "reason": "missing product_id"})
            continue
        if quantity is None:
            rejected.append(
                {
                    "item": item,
                    "reason": f"quantity must be a whole number from 1 to {MAX_QUANTITY}",
                }
            )
            continue
        if product_id not in seen:
            rejected.append(
                {
                    "item": item,
                    "reason": (
                        f"{product_id!r} did not come from a search result. "
                        f"Allowed ids: {sorted(seen) or 'none'}"
                    ),
                }
            )
            continue
        try:
            row = _service.get_product(product_id)
        except ProductNotFound:
            rejected.append({"item": item, "reason": f"{product_id!r} is not in the catalog"})
            continue
        updates.append(
            {
                "id": product_id,
                "code": row["code"],
                "name": row["name"],
                "price": row.get("price"),
                "currency": row.get("currency"),
                "uom": row.get("uom"),
                "quantity": quantity,
            }
        )

    if len(updates) == (1 if replace else 0):
        payload = _error("nothing_added", "None of the items could be added.", rejected=rejected)
        return Command(update={"messages": [_message(payload, tool_call_id)]})

    merged = add_shortlist_items(state.get("shortlist"), updates)
    payload = {
        "status": "ok" if not rejected else "partial",
        "added": len(updates) - (1 if replace else 0),
        "shortlist": merged,
        "message": f"Shortlist now has {len(merged)} line(s).",
    }
    if rejected:
        payload["rejected"] = rejected
    return Command(
        update={
            "shortlist": updates,
            "messages": [_message(payload, tool_call_id)],
        }
    )


@tool
def view_shortlist(state: Annotated[dict[str, Any], InjectedState]) -> dict[str, Any]:
    """Show the current shortlist with merged quantities."""
    items = list(state.get("shortlist") or [])
    payload: dict[str, Any] = {
        "status": "ok",
        "items": items,
        "line_count": len(items),
        "total_quantity": sum(int(item.get("quantity", 0)) for item in items),
    }
    while len(json.dumps(payload, ensure_ascii=False)) > MAX_TOOL_CHARS and payload["items"]:
        payload["items"] = payload["items"][:-1]
        payload["truncated"] = True
        payload["message"] = "Showing the lines that fit; the shortlist is longer."
    return payload


TOOLS = [search_products, get_product_details, add_to_shortlist, view_shortlist]
