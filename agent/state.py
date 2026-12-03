"""Agent state and the shortlist reducer."""

from __future__ import annotations

from typing import Annotated, Any, Optional, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def add_shortlist_items(
    existing: Optional[list[dict[str, Any]]],
    updates: Optional[list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Merge shortlist updates into the current list.

    - new products are appended;
    - an item with an id already in the list has its quantity summed;
    - a ``{"replace": True}`` signal clears the list first, and any items after
      the signal in the same update are added to the empty list.
    """
    items = [dict(item) for item in (existing or [])]
    for update in updates or []:
        if not isinstance(update, dict):
            continue
        if update.get("replace"):
            items = []
            continue
        product_id = update.get("id")
        if not product_id:
            continue
        quantity = int(update.get("quantity", 1))
        for item in items:
            if item.get("id") == product_id:
                item["quantity"] = int(item.get("quantity", 0)) + quantity
                break
        else:
            items.append({**update, "id": product_id, "quantity": quantity})
    return items


def add_seen_ids(existing: Optional[list[str]], updates: Optional[list[str]]) -> list[str]:
    """Accumulate product ids the agent has seen, newest last, capped at 50.

    Accumulating (rather than replacing) lets the agent add products found in
    two separate searches during one turn, while still refusing ids that no
    tool ever returned.
    """
    seen = list(existing or [])
    for product_id in updates or []:
        if product_id and product_id not in seen:
            seen.append(product_id)
    return seen[-50:]


class AgentState(TypedDict, total=False):
    """State carried across turns of one conversation thread."""

    messages: Annotated[list[AnyMessage], add_messages]
    selected_product: Optional[dict[str, Any]]
    shortlist: Annotated[Optional[list[dict[str, Any]]], add_shortlist_items]
    # Ids the agent actually saw from search_products / get_product_details.
    # add_to_shortlist refuses anything outside this set, so an invented id
    # cannot reach the shortlist.
    last_search_ids: Annotated[list[str], add_seen_ids]
