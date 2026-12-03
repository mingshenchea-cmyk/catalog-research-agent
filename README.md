# Product Catalog Research Agent

An agent that turns messy product descriptions into a resolved catalog product
and a shortlist, built on the supplied `product-catalog-kit`.

The data layer (`data/products.json`, `catalog/service.py`) is used exactly as
supplied and is not modified.

## What it does

- `search_products` combines TF-IDF semantic ranking with keyword matching, and
  returns one of three outcomes: `selected`, `needs_clarification` (with the
  question and options), or `no_results`.
- `get_product_details` resolves a pick to a full record.
- `add_to_shortlist` accepts a batch of `{product_id, quantity}` items, merges
  duplicate lines, and rejects ids the agent never saw in a tool result.
- `view_shortlist` shows merged quantities.

State is a LangGraph `AgentState` with a custom `add_shortlist_items` reducer
that appends, sums quantities, and honours a `{"replace": true}` signal.

## Layout

```
agent/
  state.py        AgentState + shortlist reducer
  tools.py        the four tools
  middleware.py   turn budget + clarification guard (wrap_model_call)
  prompts.py      system prompt
  model.py        OpenAI-compatible model config
  graph.py        create_agent wiring
  cli.py          interactive CLI
services/
  search.py       hybrid ranker, confidence, 2000-char tool budget
catalog/          supplied backend (unmodified)
data/             supplied catalog (unmodified)
eval/
  queries.json    supplied 20 pairs
  run_eval.py     top-1 accuracy, before and after tuning
scripts/
  verify_catalog.py  contract checks against the supplied service
  check_model.py     one live call to the configured endpoint
  demo.py            the three demo scenarios
demo/transcripts.md  recorded demo output
tests/            reducer, scorer, tools
```

## Setup

Python 3.10+ (developed on 3.11).

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

`langgraph-prebuilt` is pinned because the newest release expects a newer
`langgraph.runtime` than `langgraph==1.0.3` provides; without the pin the
import fails.

## Configure the model

The agent talks to an OpenAI-compatible endpoint. Defaults point at a local
development proxy; override them in a `.env` file or in the shell. Copy
`.env.example` to `.env` and fill in the key:

```powershell
Copy-Item .env.example .env
```

`.env` is gitignored. Variables already set in the shell win over the file, so
you can also export them for one session:

```powershell
$env:OPENAI_API_KEY="..."
$env:OPENAI_BASE_URL="http://localhost:20128/v1"
$env:OPENAI_MODEL="groq/openai/gpt-oss-120b"
```

`OPENAI_BASE_URL` must include `/v1`; `OPENAI_MODEL` is the model id as the
gateway expects it. The model is a reasoning model, so the middleware enforces
`max_tokens` 1500: a smaller budget produces empty answers. Parallel tool calls
are disabled because the tools read state written by earlier tools.

Check the endpoint first:

```powershell
python -m scripts.check_model
```

## Run

```powershell
python -m agent.cli
python -m agent.cli --query "armoured cable 6mm"
```

The CLI uses `ainvoke` because `search_products` is async.

Reproduce the demo (needs the endpoint):

```powershell
python -m scripts.demo --out demo/transcripts.md
```

## Eval

No model or key needed.

```powershell
python eval/run_eval.py
```

Prints top-1 accuracy for the baseline and tuned configurations, and the names
of failing queries, not just totals.

## Tests

```powershell
python -m pytest -q
```

## Verify the supplied catalog service

```powershell
python -m scripts.verify_catalog
```

This prints PASS/FAIL against the documented contract. Several checks fail on
purpose: the findings are recorded in `WRITEUP.md`.
