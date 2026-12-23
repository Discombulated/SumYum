# Engineering RFC: SumYum reliability and India-first agent roadmap

- Status: Implemented baseline / proposed next milestones
- Owner: SumYum project
- Last updated: 2026-12-23

## 1. Problem

A restaurant agent is only useful when it can complete a real workflow safely. A fluent answer is not enough: it must retrieve the right outlet, check current inventory, collect missing booking fields, obtain explicit consent, and commit exactly once. In production, the inference provider can throttle or fail while the booking database remains available. The system must make those boundaries visible.

The current prototype uses synthetic data (60 locations in 10 cities), SQLite, an OpenAI-compatible tool-calling interface, and a deterministic offline mock. It is not connected to a restaurant POS and must not be described as production-ready.

## 2. Goals

1. Keep the model replaceable behind a small provider interface.
2. Retry transient inference failures within a bounded latency budget.
3. Never retry or silently repeat a side-effecting reservation write.
4. Keep the database authoritative for availability and reservation state.
5. Measure latency and tool outcomes without logging prompts, phone numbers, or guest names.
6. Make agent behavior reproducible through deterministic tests and explicit live-model evaluations.
7. Design for multilingual Indian usage, including code-mixing and voice, without translating booking entities blindly.

## 3. Non-goals

- Claiming real restaurant availability or real partner integrations.
- Letting the LLM write directly to the database.
- Automatically confirming a booking based on model confidence.
- Persisting raw audio or personal conversation data in the prototype.
- Optimizing for benchmark scores without measuring task completion and safety.

## 4. Architecture and trust boundaries

```
Chat UI / future voice channel
        |
        v
Conversation agent (bounded tool loop)
        |                         |
        | tool schemas             | provider interface
        v                         v
Validated tool dispatcher      OpenAI-compatible client
        |                         |
        v                         v
SQLite source of truth        NVIDIA NIM / other endpoint
        |
        v
Reservation constraints + unique index
```

The model proposes tool calls. The dispatcher validates shape and required fields. The database validates business rules and uniqueness. A separate confirmation gate holds a proposed reservation until the user explicitly confirms. The model cannot override this gate by setting a JSON flag.

## 5. Reliability policy

### Inference calls
- Default timeout: 45 seconds.
- Retry only transient network failures, HTTP 429, and HTTP 5xx.
- Maximum attempts: three total (initial + two retries).
- Exponential backoff; honor a bounded Retry-After value.
- Do not retry authentication, invalid-request, or other 4xx responses.
- Do not log prompts, tool arguments, credentials, guest names, or phone numbers.
- For Sarvam Token Factory, reuse one opaque per-agent `x-session-affinity` ID so multi-turn requests can reuse cached context; never place personal data in this header.
- Record provider host, model, attempt count, latency, and outcome only.

### Reservation writes
- A model tool call is a proposal, not authorization.
- The agent asks for explicit confirmation before dispatching a create operation.
- Database constraints remain the final defense against double booking.
- If a write outcome is ambiguous due to a network failure in a future remote DB, query by idempotency key before retrying. Never blindly replay a booking write.

### Failure behavior
- Inference outage: show a retryable, non-technical message to the guest.
- Invalid tool arguments: return a structured error to the agent and ask for missing data.
- No availability: offer alternatives returned by the database; never invent slots.
- Database conflict: explain that the slot was taken and re-check availability.

## 6. Observability

The client emits metadata-only log events:
- `llm_request_complete`: provider host, model, attempt, latency_ms.
- `llm_transient_http_error`: status and retry number.
- `llm_transient_network_error`: retry number.

Next production metrics:
- request count and error rate by provider/model;
- p50/p95/p99 inference latency;
- tool-call count, invalid-argument rate, and tool latency;
- booking funnel: search → availability → confirmation → confirmed;
- reservation conflict rate;
- language distribution and fallback rate, aggregated without raw transcripts.

## 7. India-first language and voice plan

The conversation core should operate on normalized, typed booking fields. Language adaptation belongs at the edges:
- Saaras ASR for speech input and native-language transcription.
- Mayura for conversational translation/code-mix where needed.
- Sarvam Token Factory is now a supported optional reasoning backend via `SARVAM_API_KEY`, defaulting to `sarvam-105b-conversations`. Its live credentials/model quality have not yet been tested in this repo.
- Bulbul TTS for spoken confirmations.

Do not translate dates, phone numbers, reservation codes, proper nouns, or amounts as untyped prose. Keep canonical values (ISO date, 24-hour time, integer party size, INR amount) separate from the display text. Preserve the original utterance for user-visible clarification, subject to privacy policy.

These are planned integrations until credentials, implementation, and end-to-end tests exist.

## 8. Evaluation gates

A release candidate must pass:
- deterministic unit and integration tests;
- live provider smoke test for tool calling;
- task-level live evaluation across search, recommendation, availability, booking confirmation, cancellation, and missing-field clarification;
- safety checks that a booking is never committed before an explicit user confirmation;
- latency report with provider/model and sample count.

Do not use mock-mode pass rates as evidence of live model quality.

## 9. Milestones

| Milestone | Deliverable | Acceptance criterion |
|---|---|---|
| M1 | Provider config + bounded retries | Retryable 429/5xx/network failures; no retry on 401 |
| M2 | Agent safety tests | No booking before confirmation; no invented slot |
| M3 | Live eval harness | Tool choice and argument correctness measured on fixed cases |
| M4 | Indic edge adapters | ASR/translation/TTS separately testable; entities preserved |
| M5 | Production data adapter | POS sync, idempotency keys, audit trail, managed DB |
| M6 | Operational dashboard | p95/p99 latency, errors, tool funnel, booking conflicts |

## 10. Open questions

- Which POS/table-inventory systems are integration targets?
- What are the retention and consent requirements for voice recordings?
- Which languages and code-mix patterns are highest priority based on real users?
- What is the business latency SLO for search versus voice booking?
- Should availability be held temporarily during confirmation, and if so, for how long?
