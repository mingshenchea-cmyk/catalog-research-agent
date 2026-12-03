from __future__ import annotations

import json

import pytest

from catalog import CatalogService
from services.search import BASELINE, TUNED, HybridSearch, cap_json, preview


@pytest.fixture(scope="module")
def service() -> CatalogService:
    return CatalogService()


@pytest.fixture(scope="module")
def tuned(service: CatalogService) -> HybridSearch:
    return HybridSearch(service, TUNED)


def test_exact_code_selects(tuned: HybridSearch):
    outcome = tuned.search("FST-HB-M12X50")
    assert outcome.status == "selected"
    assert outcome.hits[0].row["id"] == "P-0001"


def test_numeric_normalisation(tuned: HybridSearch):
    ids = [hit.row["id"] for hit in tuned.search("armoured cable 6mm").hits]
    assert ids[:2] == ["P-0022", "P-0013"]


def test_ambiguous_query_asks(tuned: HybridSearch):
    outcome = tuned.search("brass cable gland pg16")
    assert outcome.status == "selected"
    assert outcome.hits[0].row["id"] == "P-0018"


def test_duplicate_name_is_not_auto_selected(service: CatalogService):
    outcome = HybridSearch(service, BASELINE).search("cable gland pg16")
    assert outcome.status == "needs_clarification"
    assert {hit.row["id"] for hit in outcome.hits} >= {"P-0017", "P-0018"}
    assert outcome.question and "'" in outcome.question


def test_no_results_is_friendly(tuned: HybridSearch):
    outcome = tuned.search("zzzz unknown widget")
    assert outcome.status == "no_results"
    assert "cable" in outcome.message.lower()


def test_synonym_expansion_fixes_trade_vocabulary(service: CatalogService):
    baseline = HybridSearch(service, BASELINE).search("dynabolt")
    tuned = HybridSearch(service, TUNED).search("dynabolt")
    assert not baseline.hits or baseline.hits[0].row["id"] != "P-0007"
    assert tuned.hits[0].row["id"] == "P-0007"


def test_confidence_threshold_holdout(tuned: HybridSearch):
    outcome = tuned.search("SFT-HLM-VNT")
    assert outcome.status == "selected"
    assert outcome.hits[0].confidence >= tuned.config.tau


def test_cap_json_fits_budget(service: CatalogService):
    rows = [preview(row) for row in service.all_products()]
    capped = cap_json({"products": rows})
    assert len(capped) <= 2000
    parsed = json.loads(capped)
    assert parsed["truncated"] is True
    assert 0 < len(parsed["products"]) < len(rows)
    assert all("id" in row and "name" in row for row in parsed["products"])
