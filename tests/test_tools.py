from __future__ import annotations

import asyncio
import json

from agent.tools import add_to_shortlist, get_product_details, search_products, view_shortlist

STATE = {"shortlist": [], "last_search_ids": ["P-0001"], "selected_product": None}


def run(tool, **kwargs):
    if tool.coroutine is not None:
        return asyncio.run(tool.coroutine(**kwargs))
    return tool.func(**kwargs)


def payload(command_or_dict):
    if isinstance(command_or_dict, dict):
        return command_or_dict
    message = command_or_dict.update["messages"][0]
    return json.loads(message.content)


def test_search_auto_selects_and_updates_state():
    command = run(search_products, query="FST-HB-M12X50", state=STATE, tool_call_id="call-1")
    data = payload(command)
    assert data["status"] == "selected"
    assert command.update["selected_product"]["id"] == "P-0001"
    assert command.update["last_search_ids"] == ["P-0001"]


def test_search_clarification_options_are_capped():
    command = run(search_products, query="cable gland", state=STATE, tool_call_id="call-2")
    data = payload(command)
    assert data["status"] in {"selected", "needs_clarification"}
    assert len(command.update["messages"][0].content) <= 2000
    if data["status"] == "needs_clarification":
        assert data["question"]
        assert 1 < len(data["options"]) <= 5


def test_invented_product_id_is_rejected():
    command = run(
        add_to_shortlist,
        items=[{"product_id": "P-9999", "quantity": 1}],
        state=STATE,
        tool_call_id="call-3",
    )
    data = payload(command)
    assert data["status"] == "error"
    assert data["error"] == "nothing_added"
    assert "shortlist" not in command.update


def test_invalid_quantity_is_graceful():
    for bad in [0, -2, "two", True, 10_001]:
        command = run(
            add_to_shortlist,
            items=[{"product_id": "P-0001", "quantity": bad}],
            state=STATE,
            tool_call_id="call-4",
        )
        data = payload(command)
        assert data["status"] == "error", bad
        assert "quantity must be" in data["message"] or "nothing_added" in data.get("error", ""), bad


def test_batch_add_merges_in_one_command():
    state = {"shortlist": [{"id": "P-0001", "name": "Hex Bolt", "quantity": 2}], "last_search_ids": ["P-0001", "P-0002"]}
    command = run(
        add_to_shortlist,
        items=[
            {"product_id": "P-0001", "quantity": 1},
            {"product_id": "P-0002", "quantity": 3},
        ],
        state=state,
        tool_call_id="call-5",
    )
    assert len(command.update["shortlist"]) == 2
    assert command.update["messages"][0].content


def test_details_not_found_is_graceful():
    command = run(
        get_product_details,
        product_id="P-9999",
        state=STATE,
        tool_call_id="call-6",
    )
    data = payload(command)
    assert data["status"] == "error"
    assert data["error"] == "product_not_found"


def test_details_marks_id_as_seen():
    command = run(
        get_product_details,
        product_id="P-0018",
        state=STATE,
        tool_call_id="call-7",
    )
    assert command.update["last_search_ids"] == ["P-0018"]
    assert command.update["selected_product"]["id"] == "P-0018"


def test_view_shortlist_returns_items_and_totals():
    state = {"shortlist": [{"id": "P-0001", "quantity": 2}, {"id": "P-0002", "quantity": 3}]}
    data = run(view_shortlist, state=state)
    assert data["line_count"] == 2
    assert data["total_quantity"] == 5
    assert len(json.dumps(data)) <= 2000
