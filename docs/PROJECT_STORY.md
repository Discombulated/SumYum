# SumYum: project story for a technical interview

## One-line summary

Built a tool-calling restaurant reservation agent with a replaceable inference layer, a database-enforced booking workflow, provider retry behavior, and a reproducible live-model evaluation harness.

## Problem

A restaurant assistant should not merely produce plausible text. It must retrieve structured outlet data, check availability, ask for missing booking details, obtain explicit consent, and avoid double-booking. The model is probabilistic; inventory and reservation writes must not be.

## Engineering decisions worth discussing

1. **LLM as planner, not authority.** The model chooses tools. The application validates arguments, and SQLite is the source of truth.
2. **Confirmation as a hard boundary.** A proposed booking is held in memory and is not committed until the user explicitly confirms. The agent now rejects incomplete booking proposals before even showing a confirmation prompt.
3. **Database-level concurrency protection.** A partial unique index prevents confirmed reservations from taking the same table/date/time slot.
4. **Provider portability.** One OpenAI-compatible client supports NVIDIA NIM, Sarvam Token Factory, and generic compatible endpoints. NVIDIA Inkling 2 Mini is the tested default; Sarvam 105B Conversations is available when a Sarvam key is configured.
5. **Bounded retries.** The client retries transient network, 429 and 5xx failures with bounded backoff, and does not retry authentication or other non-transient 4xx errors.
6. **Observable without leaking user data.** Metadata-only logs record provider, model, attempt and latency; prompts and guest details are not logged.
7. **Measured model behavior.** A read-only live harness checks tool selection and exact arguments, and reports latency rather than relying only on a polished demo transcript.

## Evidence currently in the repository

- Unit/integration CI: 31 tests passed in 0.38 seconds on the last completed run before the most recent provider/session-affinity test additions.
- Offline mock evaluation: 8/8 cases passed. This validates deterministic business logic, not live model quality.
- NVIDIA Inkling 2 Mini live evaluation: 4/4 read-only cases passed; p50 2.42 s and p95 8.09 s across four requests. This is a small smoke sample, not a production benchmark.
- NVIDIA NIM tool-call smoke test: passed for the `search_locations` function.
- Sarvam Token Factory configuration and session-affinity support are implemented, but a live Sarvam API key has not been configured or tested in this repository.

## Honest limitations

- Restaurant data is synthetic; no POS, payment, or real inventory integration exists.
- SQLite is a prototype storage layer, not a multi-tenant production database.
- Voice input/output via Saaras and Bulbul is a planned integration, not shipped functionality.
- The four-case live evaluation is too small to establish a quality or latency SLO.
- No production load test, tracing backend, deployment, or on-call history is claimed.

## Suggested interview walkthrough

Start with the trust boundary and why the LLM cannot commit a booking. Then show the unique database constraint, the retry policy, the exact live-evaluation report, and the CI suite. Finish with the limitations and the next experiment you would run: test multilingual booking utterances with Saaras/Mayura, measure entity preservation, and compare the live tool-call success rate against English baselines.
