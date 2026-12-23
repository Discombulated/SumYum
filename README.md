# SumYum Reservation Assistant — v1.1

SumYum is a conversational restaurant-discovery and reservation prototype for a fictional chain of 60 locations across 10 Indian cities. It demonstrates an LLM tool-calling agent, a confirmation-gated booking flow, SQLite-backed availability, an MCP-compatible tools interface, and an optional Sarvam-powered voice channel with speech recognition and personal voice cloning.

> **Assignment prototype.** Restaurant, table, price and rating data are synthetic. This is not connected to a live restaurant POS or inventory system.

## What is included

- Streamlit chat and microphone interface.
- OpenAI-compatible LLM client with function/tool calling, bounded retries for transient inference failures, and metadata-only latency logs. NVIDIA NIM remains the default when `NVIDIA_API_KEY` is set.
- Optional Sarvam voice channel: Saaras v4 speech-to-text, consent-gated Instant Voice Cloning (Beta), and spoken replies in the cloned voice.
- Six tools: `search_locations`, `recommend`, `check_availability`, `create_reservation`, `cancel_reservation`, and `get_reservation`.
- Explicit user-confirmation gate before a booking is committed.
- SQLite partial UNIQUE index that prevents two confirmed reservations for the same table/date/time slot, including concurrent attempts.
- Explainable recommendation scoring based on cuisine, area, budget, rating and party fit.
- MCP-compatible JSON-RPC stdio server implementing the tools subset: `initialize`, `ping`, `tools/list`, and `tools/call`.
- Deterministic offline mock mode for demos and tests. Mock mode is **not an LLM** and is labelled accordingly.

## Architecture

```
Microphone -- Saaras v4 ASR --+
                              |
Text chat --------------------+--> SumYum Agent --> booking tools --> SQLite
                                      |
                                      +--> NVIDIA NIM LLM (default if configured)
                                      |
                                      +--> Sarvam Instant Voice Cloning --> spoken reply
```

## Setup

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Use .env.example as a reference for environment variables
```

### Run offline (mock mode)

No API key is needed for text-only mock mode:

```bash
streamlit run app_streamlit.py
```

### Run the live reservation agent

For NVIDIA's free hosted endpoint, set `NVIDIA_API_KEY`. SumYum defaults to Thinking Machines Inkling 2 Mini through NVIDIA NIM:

```bash
export NVIDIA_API_KEY="your-nvidia-api-key"
streamlit run app_streamlit.py
```

Default model: `thinkingmachines/inkling-2-mini`. You can override `LLM_BASE_URL` or `LLM_MODEL`. Alternatively, set `SARVAM_API_KEY` to use Sarvam Token Factory's `sarvam-105b-conversations` at `https://api.sarvam.ai/v2`. Provider precedence is `LLM_API_KEY`, then `NVIDIA_API_KEY`, then `SARVAM_API_KEY`. Never commit keys.

### Enable Sarvam speech and your cloned voice

Set `SARVAM_API_KEY` in the server environment (or Streamlit secrets). This is independent of the LLM key, so NVIDIA can continue to power the agent while Sarvam handles voice.

1. Open **Set up your cloned voice** in the sidebar.
2. Record a clean 10–15 second sample of your own voice in a quiet room.
3. Choose the language spoken in the sample and explicitly confirm consent.
4. Create the clone. SumYum displays the returned `SARVAM_VOICE_ID`; save it as an environment variable or Streamlit secret to reuse it after restarting.
5. Use **Talk to SumYum** to record a request. Saaras v4 transcribes the speech, the normal reservation agent processes it, and Sarvam generates the reply in your cloned voice.

Voice integration details:
- Speech recognition: `POST /speech-to-text`, model `saaras:v4`, code-mixed mode.
- Voice cloning: Sarvam Instant Voice Cloning (Beta), using a saved `voice_id`.
- Speech generation: `POST /voices/clone`; generated text is capped at 1,000 characters per call.
- Sarvam's voice-cloning API is usage-billed per generated character. Check the current Sarvam dashboard pricing before testing.
- The first version uses short recorded clips rather than always-on, low-latency streaming. Realtime ASR and cloned-voice WebSocket streaming are future improvements.
- Clone only your own voice or a voice whose speaker has explicitly authorized it. Do not collect or retain customer recordings beyond what is needed for the request.

### MCP-compatible server

```bash
python -m sumyum.mcp_server sumyum.db
```

The server reads one JSON-RPC message per line from stdin and writes responses to stdout. It implements the MCP tools subset over stdio only; resources, prompts, sampling and streamable HTTP are not implemented. It is therefore described as MCP-compatible, not fully MCP-compliant.

## Engineering notes

- [Reliability RFC and roadmap](docs/ENGINEERING_RFC.md)
- [Prompt engineering](docs/PROMPT_ENGINEERING.md)
- [India-first language and voice integration](docs/INDIC_LANGUAGE_PLAN.md)
- [Live evaluation report](docs/LIVE_EVALUATION.md)
- [Demo walkthrough](docs/DEMO_SCRIPT.md)
- [Project story](docs/PROJECT_STORY.md)

## Tests and evaluation

```bash
python -m pytest tests/ -q
python eval/run_eval.py
# Optional: live model tool-selection benchmark (read-only)
NVIDIA_API_KEY=... python eval/live_eval.py
```

The suite covers deterministic seeding, search and recommendations, availability, booking/cancellation, database-level double-booking prevention, tool dispatch, confirmation gating, the MCP tools subset, the fake-LLM agent loop, provider configuration, tool-call normalization, retry behavior, and offline Sarvam adapter tests. Sarvam API calls are mocked in unit tests; a live voice test requires a real `SARVAM_API_KEY` and user-provided reference recording.

## Data and operational assumptions

- 60 synthetic locations: 10 cities × 6 areas.
- Synthetic cuisine, rating, price band, dietary options and table inventory.
- Bookable slots are every 30 minutes from 11:00 to 22:30.
- One table is assigned per reservation; a single table must seat the full party (maximum party size 20).
- Guest identity is a name and optional phone number. There is no authentication, payment or deposit flow.
- SQLite is used for this prototype. A production multi-outlet deployment would require a managed database and reliable POS/table-inventory synchronisation.

## Not implemented

No live POS integration, WhatsApp, always-on full-duplex streaming, multilingual workflow guarantees, waitlist, reminders/no-show recovery, booking modification, deposits/payments, loyalty profiles, or production monitoring. The current voice path is push-to-talk with short clips, not a production telephony agent.

## Security

- `.env`, database files, virtual environments, Python caches and Streamlit secrets are ignored by Git.
- Keep provider keys in environment variables or a secret manager; never put them in client-side code.
- Voice cloning is consent-gated. Use only a voice you own or have explicit permission to clone.
- Do not put real guest personal data in this synthetic prototype.

## Submission checklist

- [ ] Record and link a demo video (recommendation → availability → confirmation → booking code → cancellation, plus voice demo).
- [ ] Set repository visibility to private before sharing with reviewers.
- [ ] Grant reviewers access separately if required.
- [ ] Re-run tests from a clean clone and verify no secrets or database files are committed.
