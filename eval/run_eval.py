"""Evaluation harness for the hybrid search ranker.

Runs the 20 fixed query/expected pairs through ``HybridSearch`` under two
configurations and reports top-1 accuracy plus the *names* of failing queries.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from catalog import CatalogService  # noqa: E402
from services.search import BASELINE, TUNED, HybridSearch, SearchConfig  # noqa: E402

QUERIES = ROOT / "eval" / "queries.json"


def run(config: SearchConfig, name: str) -> dict:
    service = CatalogService()
    search = HybridSearch(service, config)
    pairs = json.loads(QUERIES.read_text(encoding="utf-8"))
    failures = []
    for pair in pairs:
        outcome = search.search(pair["query"])
        top = outcome.hits[0].row["id"] if outcome.hits else None
        if top != pair["expected_id"]:
            failures.append(
                {
                    "query": pair["query"],
                    "expected": pair["expected_id"],
                    "got": top,
                }
            )
    return {
        "name": name,
        "passed": len(pairs) - len(failures),
        "total": len(pairs),
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", choices=["baseline", "tuned", "both"], default="both")
    args = parser.parse_args()

    configs = []
    if args.config in ("baseline", "both"):
        configs.append(("baseline", BASELINE))
    if args.config in ("tuned", "both"):
        configs.append(("tuned", TUNED))

    results = [run(cfg, name) for name, cfg in configs]
    for result in results:
        print(f"\n{result['name']}: top-1 {result['passed']}/{result['total']}")
        for failure in result["failures"]:
            print(f"  FAIL {failure['query']!r}: expected {failure['expected']}, got {failure['got']}")

    if len(results) == 2:
        before = {f["query"] for f in results[0]["failures"]}
        after = {f["query"] for f in results[1]["failures"]}
        print("\nfixed by tuning:", sorted(before - after) or "none")
        print("broken by tuning:", sorted(after - before) or "none")


if __name__ == "__main__":
    main()
