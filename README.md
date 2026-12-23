# SumYum Reservation Assistant — v1.0

SumYum is a conversational restaurant-discovery and reservation prototype for a fictional chain of 60 locations across 10 Indian cities. It demonstrates an LLM tool-calling agent, a confirmation-gated booking flow, SQLite-backed availability, and an MCP-compatible tools interface.

> **Version 1.0 / assignment prototype.** Restaurant, table, price and rating data are synthetic. This is not connected to a live restaurant POS or inventory system.

## What is included

- Streamlit chat frontend.
- OpenAI-compatible chat-completions client with function/tool calling. The model chooses intent and tools; application code validates and executes them.
- Six tools: `search_locations`, `recommend`, `check_availability`, `create_reservation`, `cancel_reservation`, and `get_reservation`.
- Explicit user-confirmation gate before a booking is committed.
- SQLite partial UNIQUE index that prevents two confirmed reservations for the same table/date/time slot, including concurrent attempts.
- Explainable recommendation scoring based on cuisine, area, budget, rating and party fit.
- MCP-compatible JSON-RPC stdio server implementing the tools subset: `initialize`, `ping`, `tools/list`, and `tools/call`.
- Deterministic offline mock mode for demos and tests. Mock mode is **not an LLM** and is labelled accordingly.

## Architecture

```
Streamlit UI (app_streamlit.py)
        |
Agent (sumyum/agent.py) ---- LLM client (sumyum/llm.py)
        |                    model selects tools in live mode
        | confirmation gate
        v
Tools (sumyum/tools.py) ---- JSON Schema + validated dispatch
        |
SQLite (sumyum/db.py) ------- seeded locations, tables, reservations
        |
MCP-compatible stdio server (sumyum/mcp_server.py)
```

## Setup

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run offline (mock mode)

No API key is needed:

```bash
streamlit run app_streamlit.py
```

The mock recognises only a limited set of example phrasings. Try:
- `Recommend Italian in Bengaluru for 4 under 3000`
- `Search locations in Mumbai`
- `Find vegan places in Pune`
- `Book location 12 tomorrow at 7pm for 4, name Asha`

### Run with a live LLM

Set credentials in your shell or secret manager; never commit API keys:

```bash
export LLM_API_KEY="your-provider-key"
export LLM_BASE_URL="https://your-provider.example/v1"
export LLM_MODEL="your-tool-calling-model-id"
streamlit run app_streamlit.py
```

The endpoint must support OpenAI-compatible `/chat/completions` and tool calling. The default base URL is `https://api.openai.com/v1`; the default model label is `llama-3.3-8b`, so set the exact model identifier supported by your provider. Live-model quality has not been evaluated as part of the offline test run.

### MCP-compatible server

```bash
python -m sumyum.mcp_server sumyum.db
```

The server reads one JSON-RPC message per line from stdin and writes responses to stdout. It implements the MCP tools subset over stdio only; resources, prompts, sampling and streamable HTTP are not implemented. It is therefore described as MCP-compatible, not fully MCP-compliant.

## Tests and evaluation

```bash
python -m pytest tests/ -q
python eval/run_eval.py
```

The test suite covers deterministic seeding, search and recommendations, availability, booking/cancellation, database-level double-booking prevention, tool dispatch, the confirmation gate, the MCP tools subset, the fake-LLM agent loop and mock end-to-end flows. The scripted evaluation runs in mock mode; it does **not** measure live LLM quality.

## Data and operational assumptions

- 60 synthetic locations: 10 cities × 6 areas.
- Synthetic cuisine, rating, price band, dietary options and table inventory.
- Bookable slots are every 30 minutes from 11:00 to 22:30.
- One table is assigned per reservation; a single table must seat the full party (maximum party size 20).
- Guest identity is a name and optional phone number. There is no authentication, payment or deposit flow.
- SQLite is used for this prototype. A production multi-outlet deployment would require a managed database and reliable POS/table-inventory synchronisation.

## Not implemented in v1.0

No live POS integration, WhatsApp or voice channels, multilingual workflow guarantees, waitlist, reminders/no-show recovery, booking modification, deposits/payments, loyalty profiles, or production monitoring. These are roadmap items, not current capabilities. See [docs/USE_CASE.md](docs/USE_CASE.md) for business strategy, assumptions, KPIs and roadmap.

## Security

- `.env`, database files, virtual environments, Python caches and Streamlit secrets are ignored by Git.
- Keep provider keys in environment variables or a secret manager.
- Do not put real guest personal data in this synthetic prototype.

## Submission checklist

- [ ] Record and link a demo video (recommendation → availability → confirmation → booking code → cancellation).
- [ ] Set repository visibility to private before sharing with reviewers.
- [ ] Grant reviewers access separately if required.
- [ ] Re-run tests from a clean clone and verify no secrets or database files are committed.
