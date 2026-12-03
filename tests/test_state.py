from __future__ import annotations

from agent.state import add_seen_ids, add_shortlist_items


def item(product_id: str, quantity: int = 1) -> dict:
    return {"id": product_id, "name": product_id, "quantity": quantity}


def test_append_new_items():
    result = add_shortlist_items(None, [item("P-1", 2), item("P-2", 1)])
    assert [line["id"] for line in result] == ["P-1", "P-2"]
    assert [line["quantity"] for line in result] == [2, 1]


def test_merge_sums_quantities():
    existing = [item("P-1", 2)]
    result = add_shortlist_items(existing, [item("P-1", 3)])
    assert len(result) == 1
    assert result[0]["quantity"] == 5


def test_replace_signal_clears_then_adds():
    existing = [item("P-1", 2), item("P-2", 1)]
    result = add_shortlist_items(existing, [{"replace": True}, item("P-3", 4)])
    assert [(line["id"], line["quantity"]) for line in result] == [("P-3", 4)]


def test_replace_signal_alone_empties():
    assert add_shortlist_items([item("P-1", 2)], [{"replace": True}]) == []


def test_batch_in_one_turn():
    result = add_shortlist_items(None, [item("P-1", 5), item("P-2", 3), item("P-1", 2)])
    assert [(line["id"], line["quantity"]) for line in result] == [("P-1", 7), ("P-2", 3)]


def test_inputs_are_not_mutated():
    existing = [item("P-1", 2)]
    add_shortlist_items(existing, [item("P-1", 3)])
    assert existing[0]["quantity"] == 2


def test_seen_ids_accumulate_and_dedupe():
    assert add_seen_ids(["P-1"], ["P-2", "P-1"]) == ["P-1", "P-2"]


def test_seen_ids_are_capped():
    ids = [f"P-{i}" for i in range(60)]
    assert len(add_seen_ids([], ids)) == 50
    assert add_seen_ids([], ids)[-1] == "P-59"
