# Write-up

## a. How the scoring works

**Normalisation.** Text is lowercased and tokenised into words and numbers.
`6.0`, `6` and the `6` in `6mm` normalise to the same token, so `armoured cable
6mm` matches `Armoured Cable 6.0mm`. A light stemmer aligns `vents`, `vented`
and `vent`. Stopwords are removed: without that, `rust loosener can` matched a
gate valve whose 3.6k-character description contains "can".

**Keyword score (0–1).** 65% query-token coverage over name, code and
description, plus 35% for the compact query appearing in the name or code
(full weight) or only in the description (0.55). Compact matching means `wd40`
still finds `WD-40`.

**Semantic score (0–1).** TF-IDF cosine between the query and a document made
of the product fields. Name and code count 3×, description 1×, so a long
description cannot dominate. Vectors are L2-normalised, which caps the effect
of document length.

**Combined score.**

```
0.55 × keyword
+ 0.45 × TF-IDF
+ 0.45 if the query equals the product name
+ 0.55 if the query equals the SKU
+ 0.15 if keyword and semantic both rank the product highly
+ 0.20 if every query token appears in the product
```

The SKU bonus is higher than the name bonus because SKUs are unique and names
are not: two rows are literally called `Cable Gland PG16`. That choice is also
what puts the real `TORQMAX` torque wrench ahead of the legacy brand stub.

**Decision.** Confidence is `score / 1.45`, capped at 1. Auto-select needs
confidence ≥ 0.50 **and** a 0.06 lead over the runner-up. With no runner-up the
bar is 0.25. Candidates below 45% of the best score are noise and are dropped,
so the question shows two cable glands rather than five weakly related rows.

**Trade-offs.** Weighting keyword above TF-IDF favours exact codes and names,
which is right for a catalog agent but weak on pure paraphrase. The margin rule
is the main guard against auto-selecting between near-identical products; it
also sends `hex bolt` to clarification, which is correct but slower. Auto-select
will be wrong when a query is generic and one variant's name happens to match
better: `safety helmet` auto-selects the plain helmet, not the vented one.

## b. What I verified about CatalogService

`scripts/verify_catalog.py` runs 18 contract checks against the supplied
service. It found:

1. **The category filter does nothing.** `search()` filters `rows` by category,
   then calls the index lookup, which searches the full index. Results are
   never filtered. `search("bolt", category="Cables & Wiring")` returns
   Fasteners rows, and a category that does not exist returns hits.
2. **Legacy paging ignores the offset inside a page.** With `page_mode="legacy"`,
   `offset=3, limit=5` returns page 0. `offset // limit` rounds the offset down.
3. **P-0055 has name and code swapped**: name `WD-40/400ML`, code
   `Multi Purpose Lubricant Spray`.
4. **Duplicate product names**: `Cable Gland PG16` is both P-0017 (nylon) and
   P-0018 (brass). The duplicate is why clarification exists.
5. **Near-duplicate categories**: `Electrical` and `Electricals`.
6. **Null price or stock** on three rows (`P-0008`, `P-0053`, `0090012`).
7. **One row is 3,789 characters** (`P-0061`, a gate valve with a 3,635-character
   description), more than the 2,000-character tool budget on its own.
8. **Returned rows are mutable references.** Mutating a row from `get_product`
   changes the in-memory catalog for later calls.

I also checked the parts that do work: `search` returns ranked rows, strict
paging advances correctly, `limit <= 0` returns nothing, `search_async` matches
`search`, `get_product` raises `ProductNotFound`, `list_categories` is sorted,
and the catalog has 63 rows.

None of this was patched. The agent filters categories itself, never passes
`offset`, treats rows as read-only, and caps every tool result.

**The 2,000-character budget.** Tool payloads keep only `id, code, name,
category, price, currency, uom, stock`, plus a 140-character description
preview. `cap_json` clears description text first, then drops whole list entries
from the end. Ids, names, codes, prices and quantities are never rewritten.

## c. Eval numbers

`python eval/run_eval.py`

| config | top-1 | failing queries |
|---|---|---|
| baseline hybrid | 14/20 | `elcb`, `rust loosener can`, `disposable hand protection`, `fluorescent worker jacket`, `spike arrestor for switchboard`, `dynabolt` |
| tuned | 20/20 | none |

The kit's keyword ranking scores 10/20 on the same pairs.

The single tuning change is the trade-synonym lexicon: `elcb → rccb`,
`dynabolt → anchor bolt`, `fluorescent → high visibility`,
`spike arrestor → surge arrester`, `hand protection → gloves`,
`rust loosener → penetrating lubricant`, plus `switchboard → distribution
board`. It appends tokens; the user's own words keep full weight.

**Honest caveat.** I added that lexicon *after* reading the failing queries.
20/20 measures how well the lexicon covers these 20 pairs, not general search
quality. A held-out query with a synonym outside the table will fail, and the
lexicon is the least principled part of the design. The baseline 14/20 is the
more meaningful number, and it is only 4 points above the supplied keyword
ranking. With more time the lexicon would be replaced by embeddings.

## d. What stops an invented product id

`add_to_shortlist` validates every `product_id` against `last_search_ids`. That
field is written only by `search_products` (the ids actually shown to the model)
and `get_product_details` (the id that was actually fetched). An id that was
never in a tool result is rejected with the allowed list, and no state changes.

A second guard is middleware: while the latest tool result is
`needs_clarification`, `ClarificationGuardMiddleware` removes
`add_to_shortlist` from the model's tool list. The agent cannot skip the user's
choice and add an unresolved option.

**What is still open.** The guard cannot check that the user's words match the
id the model chooses. If the agent called `get_product_details("P-0017")` when
the user said "the brass one", state would hold the wrong product and the add
would pass. The system prompt says to map the reply to an option, but nothing
verifies that mapping. Fixing it would need the tool to show options in a
structured way and a confirmation step before selection.

## e. What I would improve with more time

Replace the hand-built synonym lexicon with real embeddings, and expand the
eval to at least 100 queries written before looking at results. The current
20-query set is too small to distinguish a real ranking improvement from a
lexicon fitted to the sample.
