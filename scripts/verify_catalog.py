"""Verify the supplied CatalogService against its documented contract.

The task treats the catalog service as a third-party API. This script is the
evidence for write-up question (b): what was checked, and what was found.

Run: python scripts/verify_catalog.py
Exit code is 0 when the script ran; observations are printed, not asserted
away, because some of them are bugs in code we are not allowed to patch.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from catalog import CatalogService, ProductNotFound  # noqa: E402

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, passed: bool, detail: str = "") -> None:
    CHECKS.append((name, passed, detail))


def main() -> None:
    svc = CatalogService()
    plain = CatalogService(page_mode="legacy")

    check("search returns ranked rows", bool(svc.search("hex bolt")))
    check("search top-1 for 'hex bolt' is P-0001", svc.search("hex bolt")[0]["id"] == "P-0001")

    # Category contract -------------------------------------------------
    bolts = svc.search("bolt", category="Cables & Wiring", limit=10)
    check(
        "category filter returns only the requested category",
        all(row["category"] == "Cables & Wiring" for row in bolts),
        f"got categories {sorted({row['category'] for row in bolts})}",
    )
    unknown = svc.search("bolt", category="No Such Category", limit=10)
    check(
        "unknown category returns nothing",
        unknown == [],
        f"returned {len(unknown)} rows for a category that does not exist",
    )

    # Paging contract ---------------------------------------------------
    first = svc.search("cable", limit=2, offset=0)
    second = svc.search("cable", limit=2, offset=2)
    check("strict paging advances with offset", [r["id"] for r in first] != [r["id"] for r in second])
    legacy_zero = plain.search("cable", limit=5, offset=0)
    legacy_three = plain.search("cable", limit=5, offset=3)
    check(
        "legacy paging honours an offset inside a page",
        [r["id"] for r in legacy_zero] != [r["id"] for r in legacy_three],
        f"offset 0 -> {[r['id'] for r in legacy_zero]}, offset 3 -> {[r['id'] for r in legacy_three]}",
    )
    check("limit=0 returns no rows", svc.search("cable", limit=0) == [])

    # Lookups -----------------------------------------------------------
    check("get_product returns the requested id", svc.get_product("P-0001")["id"] == "P-0001")
    try:
        svc.get_product("P-9999")
        missing_raises = False
    except ProductNotFound:
        missing_raises = True
    check("get_product raises ProductNotFound for an unknown id", missing_raises)
    check(
        "search_async matches search",
        [r["id"] for r in asyncio.run(svc.search_async("cable", limit=3))]
        == [r["id"] for r in svc.search("cable", limit=3)],
    )
    check("all_products returns 63 rows", len(svc.all_products()) == 63)
    check(
        "list_categories is sorted",
        svc.list_categories() == sorted(svc.list_categories()),
    )

    # Data quality ------------------------------------------------------
    cats = svc.list_categories()
    check(
        "no near-duplicate categories",
        not ("Electrical" in cats and "Electricals" in cats),
        "both 'Electrical' and 'Electricals' exist",
    )
    oversized = [
        row["id"] for row in svc.all_products() if len(row.get("description") or "") > 2000
    ]
    check(
        "every product record fits the 2000-character tool budget",
        not oversized,
        f"too large: {oversized}",
    )
    wd40 = svc.get_product("P-0055")
    check(
        "name and code are not swapped",
        " " not in wd40["code"],
        f"name={wd40['name']!r}, code={wd40['code']!r}",
    )
    duplicate_names = {}
    for row in svc.all_products():
        duplicate_names.setdefault(row["name"], []).append(row["id"])
    duplicates = {name: ids for name, ids in duplicate_names.items() if len(ids) > 1}
    check(
        "product names are unique",
        not duplicates,
        f"duplicate names: {duplicates}",
    )
    nulls = [
        (row["id"], field)
        for row in svc.all_products()
        for field in ("price", "stock")
        if row[field] is None
    ]
    check("price and stock are always present", not nulls, f"null values: {nulls}")

    # Aliasing: rows are returned by reference, so a caller can mutate the
    # in-memory catalog. The agent must treat returned dicts as read-only.
    row = svc.get_product("P-0001")
    original = row["name"]
    row["name"] = "MUTATED"
    check(
        "returned rows are safe to mutate",
        svc.get_product("P-0001")["name"] == original,
        "get_product returns a reference; changes leak into the catalog",
    )
    svc.get_product("P-0001")["name"] = original

    # Report ------------------------------------------------------------
    failures = 0
    for name, passed, detail in CHECKS:
        status = "PASS" if passed else "FAIL"
        failures += 0 if passed else 1
        print(f"{status}  {name}")
        if detail:
            print(f"      {detail}")
    print(f"\n{len(CHECKS) - failures}/{len(CHECKS)} contract checks passed")


if __name__ == "__main__":
    main()
