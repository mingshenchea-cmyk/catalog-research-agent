"""Hybrid catalog search: TF-IDF semantics plus keyword matching.

``CatalogService`` gives us a keyword-only ranking and no confidence signal.
This module builds its own index over the same rows, combines a semantic
(TF-IDF cosine) score with a keyword score, and turns the result into one of
three decisions: auto-select, ask the user, or report nothing found.

Everything here is local and deterministic: no model downloads, no network.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from catalog import CatalogService

TOKEN_RE = re.compile(r"[a-z]+|\d+(?:\.\d+)?")
COMPACT_RE = re.compile(r"[^a-z0-9]+")

# Function words that carry no catalog meaning. Without this, "rust loosener
# can" matched a gate valve because its 3.6k-character description contains
# "can", and "spike arrestor for switchboard" matched a flexible cable.
STOPWORDS = {
    "a", "an", "and", "any", "are", "as", "at", "be", "by", "can", "do",
    "for", "from", "get", "i", "in", "is", "it", "me", "my", "need", "of",
    "on", "or", "please", "the", "to", "want", "with", "you",
}

# Trade vocabulary, not per-query fixes: ELCB/RCCB, DynaBolt/anchor, hi-vis,
# spike arrestor/surge arrester are pairs a counter clerk uses interchangeably.
# Expansion only appends tokens; the user's own words keep their full weight.
PHRASE_SYNONYMS = {
    "hard hat": ["helmet"],
    "high vis": ["high", "visibility"],
    "hi vis": ["high", "visibility"],
    "spike arrestor": ["surge", "arrester"],
    "surge arrestor": ["surge", "arrester"],
    "hand protection": ["gloves"],
    "worker jacket": ["vest"],
}
WORD_SYNONYMS = {
    "elcb": ["rccb"],
    "dynabolt": ["anchor", "bolt"],
    "fluorescent": ["high", "visibility"],
    "disposable": ["examination"],
    "loosener": ["penetrating", "lubricant"],
    "rust": ["penetrating"],
    "switchboard": ["distribution", "board"],
    "jacket": ["vest"],
}


# Field weights when building document vectors. A name or SKU hit is worth more
# than a description hit, and this also keeps long descriptions (P-0061 is
# 3.6k characters) from dominating the semantic score.
FIELD_WEIGHTS = {"name": 3.0, "code": 3.0, "description": 1.0}

DESCRIPTION_PREVIEW = 140
MAX_TOOL_CHARS = 2000


@dataclass(frozen=True)
class SearchConfig:
    """Tunable numbers for the ranking. See WRITEUP.md for the reasoning."""

    keyword_weight: float = 0.55
    semantic_weight: float = 0.45
    exact_name_bonus: float = 0.45
    exact_code_bonus: float = 0.55
    both_strategies_bonus: float = 0.15
    all_tokens_bonus: float = 0.20
    confidence_scale: float = 1.45
    tau: float = 0.50
    margin: float = 0.06
    single_hit_tau: float = 0.25
    # Candidates this far below the best hit are noise, not choices.
    candidate_floor: float = 0.45
    candidate_min_score: float = 0.15
    expand_synonyms: bool = False


BASELINE = SearchConfig()
# One tuning change: trade-synonym query expansion (see WRITEUP.md).
TUNED = SearchConfig(expand_synonyms=True)


def _stem(tok: str) -> str:
    """Very light stemming so ``vents``, ``vented`` and ``vent`` align."""
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 5 and tok.endswith("ing"):
        return tok[:-3]
    if len(tok) > 4 and tok.endswith("ed"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def tokens(text: str) -> list[str]:
    """Tokenize, normalising ``6.0`` and ``6`` to the same token."""
    out: list[str] = []
    for tok in TOKEN_RE.findall(text.lower()):
        if tok in STOPWORDS:
            continue
        if tok[0].isdigit() and "." in tok:
            tok = tok.rstrip("0").rstrip(".")
        elif tok.isalpha():
            tok = _stem(tok)
        out.append(tok)
    return out


def expand_query(query: str) -> str:
    """Append trade synonyms so lexical matching can cross vocabulary gaps."""
    text = query.lower()
    extras: list[str] = []
    for phrase, synonyms in PHRASE_SYNONYMS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", text):
            extras.extend(synonyms)
    for word in tokens(text):
        extras.extend(WORD_SYNONYMS.get(word, []))
    return " ".join([query, *extras])



def compact(text: str) -> str:
    return COMPACT_RE.sub("", text.lower())


def product_text(row: dict[str, Any]) -> dict[str, str]:
    return {
        "name": row.get("name") or "",
        "code": row.get("code") or "",
        "description": row.get("description") or "",
    }


def preview(row: dict[str, Any]) -> dict[str, Any]:
    """Small, model-facing view of a product. Keeps tool results under budget."""
    return {
        "id": row["id"],
        "code": row["code"],
        "name": row["name"],
        "category": row["category"],
        "price": row.get("price"),
        "currency": row.get("currency"),
        "uom": row.get("uom"),
        "stock": row.get("stock"),
        "description": (row.get("description") or "")[:DESCRIPTION_PREVIEW],
    }


def cap_json(payload: Any, limit: int = MAX_TOOL_CHARS) -> str:
    """Serialize ``payload`` and shrink it until it fits the tool budget.

    Order of sacrifices: description text first (it is the only field the agent
    does not need to act), then whole list entries from the end. Ids, names,
    codes, prices and quantities are never rewritten.
    """
    import json

    text = json.dumps(payload, ensure_ascii=False)
    if len(text) <= limit:
        return text

    def strip_descriptions(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                key: ("" if key == "description" else strip_descriptions(value))
                for key, value in node.items()
            }
        if isinstance(node, list):
            return [strip_descriptions(value) for value in node]
        return node

    payload = strip_descriptions(payload)
    text = json.dumps(payload, ensure_ascii=False)

    def longest_list(node: Any) -> list | None:
        best: list | None = None
        if isinstance(node, list) and node:
            best = node
        if isinstance(node, dict):
            for value in node.values():
                candidate = longest_list(value)
                if candidate is not None and (best is None or len(candidate) > len(best)):
                    best = candidate
        elif isinstance(node, list):
            for value in node:
                candidate = longest_list(value)
                if candidate is not None and (best is None or len(candidate) > len(best)):
                    best = candidate
        return best

    while len(text) > limit:
        target = longest_list(payload)
        if target is None:
            break
        target.pop()
        if isinstance(payload, dict):
            payload["truncated"] = True
        text = json.dumps(payload, ensure_ascii=False)
    return text


@dataclass
class Hit:
    row: dict[str, Any]
    score: float
    confidence: float
    keyword: float
    semantic: float
    exact: bool
    both: bool


@dataclass
class SearchOutcome:
    status: str  # "selected" | "needs_clarification" | "no_results"
    hits: list[Hit] = field(default_factory=list)
    message: str = ""
    question: str | None = None
    category_ignored: bool = False

    def product_ids(self) -> list[str]:
        return [h.row["id"] for h in self.hits]

    def compact_hits(self, limit: int = 5) -> list[dict[str, Any]]:
        out = []
        for hit in self.hits[:limit]:
            item = preview(hit.row)
            item["confidence"] = round(hit.confidence, 3)
            out.append(item)
        return out


class HybridSearch:
    """TF-IDF + keyword ranker over ``CatalogService.all_products()``."""

    def __init__(self, service: CatalogService, config: SearchConfig | None = None):
        self.service = service
        self.config = config or BASELINE
        self.rows: list[dict[str, Any]] = service.all_products()
        self._docs: list[dict[str, Any]] = [self._index_row(row) for row in self.rows]
        self._df: dict[str, int] = {}
        for doc in self._docs:
            for token in doc["tf"]:
                self._df[token] = self._df.get(token, 0) + 1
        self._n = len(self._docs)
        for doc in self._docs:
            doc["vector"] = self._vector(doc["tf"])

    # -- index ---------------------------------------------------------

    def _index_row(self, row: dict[str, Any]) -> dict[str, Any]:
        tf: dict[str, float] = {}
        doc_tokens: set[str] = set()
        fields = product_text(row)
        for name, text in fields.items():
            weight = FIELD_WEIGHTS[name]
            for token in tokens(text):
                tf[token] = tf.get(token, 0.0) + weight
                doc_tokens.add(token)
        return {
            "row": row,
            "tf": tf,
            "tokens": doc_tokens,
            "name_compact": compact(fields["name"]),
            "code_compact": compact(fields["code"]),
            "desc_compact": compact(fields["description"]),
        }

    def _idf(self, token: str) -> float:
        return math.log((1 + self._n) / (1 + self._df.get(token, 0))) + 1.0

    def _vector(self, tf: dict[str, float]) -> dict[str, float]:
        vec = {token: count * self._idf(token) for token, count in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {token: v / norm for token, v in vec.items()}

    def _query_vector(self, query: str) -> dict[str, float]:
        tf: dict[str, float] = {}
        for token in tokens(query):
            tf[token] = tf.get(token, 0.0) + 1.0
        return self._vector(tf)

    @staticmethod
    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(v * b.get(token, 0.0) for token, v in a.items())

    # -- ranking -------------------------------------------------------

    def _keyword_score(self, doc: dict[str, Any], query: str, q_tokens: set[str]) -> float:
        if not q_tokens:
            return 0.0
        coverage = len(q_tokens & doc["tokens"]) / len(q_tokens)
        q_compact = compact(query)
        substring = 0.0
        if q_compact and q_compact in doc["name_compact"]:
            substring = 1.0
        elif q_compact and q_compact in doc["code_compact"]:
            substring = 1.0
        elif q_compact and q_compact in doc["desc_compact"]:
            substring = 0.55
        return 0.65 * coverage + 0.35 * substring

    def _score(self, query: str) -> list[Hit]:
        cfg = self.config
        expanded = expand_query(query) if cfg.expand_synonyms else query
        q_tokens = set(tokens(expanded))
        q_vec = self._query_vector(expanded)
        q_compact = compact(query)
        sem_scores = [self._cosine(q_vec, doc["vector"]) for doc in self._docs]
        sem_top = set(
            sorted(range(len(self._docs)), key=lambda i: sem_scores[i], reverse=True)[: max(1, len(self._docs) // 5)]
        )

        hits: list[Hit] = []
        for i, doc in enumerate(self._docs):
            kw = self._keyword_score(doc, expanded, q_tokens)
            sem = sem_scores[i]
            if kw <= 0 and sem <= 0:
                continue
            exact_name = bool(q_compact and q_compact == doc["name_compact"])
            exact_code = bool(q_compact and q_compact == doc["code_compact"])
            both = kw > 0 and i in sem_top
            score = cfg.keyword_weight * kw + cfg.semantic_weight * sem
            if exact_name:
                score += cfg.exact_name_bonus
            if exact_code:
                score += cfg.exact_code_bonus
            if both:
                score += cfg.both_strategies_bonus
            if q_tokens and q_tokens <= doc["tokens"]:
                score += cfg.all_tokens_bonus
            confidence = min(1.0, score / cfg.confidence_scale)
            hits.append(Hit(doc["row"], score, confidence, kw, sem, exact_name or exact_code, both))

        hits.sort(key=lambda h: (-h.score, h.row["id"]))
        return hits

    def search(self, query: str, category: str | None = None, limit: int = 5) -> SearchOutcome:
        query = (query or "").strip()
        cfg = self.config
        if not query:
            return SearchOutcome("no_results", message="Empty search. Tell me what you are looking for.")

        hits = self._score(query)
        if hits:
            floor = max(hits[0].score * cfg.candidate_floor, cfg.candidate_min_score)
            hits = [hit for hit in hits if hit.score >= floor]
        if category:
            filtered = [h for h in hits if h.row.get("category") == category]
            if filtered:
                hits = filtered

        if not hits:
            return SearchOutcome(
                "no_results",
                message=(
                    f"No products matched {query!r}. Try a shorter query, a product code, "
                    "or ask for a category such as Cables & Wiring."
                ),
            )

        cfg = self.config
        top = hits[0]
        runner_up = hits[1] if len(hits) > 1 else None
        if runner_up is None:
            confident = top.confidence >= cfg.single_hit_tau
        else:
            confident = top.confidence >= cfg.tau and (
                top.confidence - runner_up.confidence >= cfg.margin
            )
        if confident:
            return SearchOutcome("selected", hits=hits[:limit])

        question = (
            f"I found {min(len(hits), limit)} close matches for {query!r}. "
            "Which product do you mean? Reply with a name or an id."
        )
        return SearchOutcome("needs_clarification", hits=hits[:limit], question=question)

    async def search_async(
        self, query: str, category: str | None = None, limit: int = 5
    ) -> SearchOutcome:
        """Run the CPU-bound ranking off the event loop."""
        import asyncio

        return await asyncio.to_thread(self.search, query, category, limit)
