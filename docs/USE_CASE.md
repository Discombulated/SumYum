# SumYum Reservation Intelligence — Use Case & Business Strategy (v1.0)

## 1. Executive summary

SumYum is a fictional 60-location restaurant chain across 10 Indian cities. The proposed Reservation Intelligence assistant gives guests a conversational way to discover outlets, receive explainable recommendations, check table availability, and create or cancel reservations. The prototype demonstrates the core discover → check → confirm → commit loop.

This document separates **implemented prototype capabilities** from **business proposals**. All outlet data is synthetic. ROI inputs are planning assumptions, not measured performance or a forecast.

## 2. Business problem and opportunity

Restaurant reservation requests are often concentrated around lunch and dinner peaks. Phone-based handling can interrupt floor staff, create missed calls, and make it difficult to capture demand that could not be served at the requested time. Fragmented outlet-level information also makes discovery and cross-location recommendations harder.

A shared digital reservation layer could:
- Give guests a consistent discovery and booking experience across outlets.
- Reduce routine reservation calls and manual coordination.
- Offer alternative locations or time slots when the first choice is unavailable.
- Capture structured search, availability and conversion signals for demand planning.
- Make cancellation easier, allowing released capacity to be offered again.

These are intended value drivers. Their actual impact must be established through a controlled pilot.

## 3. Goal and long-term direction

**Near-term goal:** provide a reliable conversational assistant that can search 60 outlets, recommend suitable locations, check table availability, and book or cancel with explicit guest confirmation and database-enforced double-booking protection.

**Long-term direction:** extend the same agent and tool layer to multilingual voice and WhatsApp, waitlists, reminders and no-show recovery, pre-orders and occasion packages, repeat-guest recognition, and outlet-level demand insights. Later verticals could reuse the discover/check/confirm/commit pattern for appointments, subject to separate product and compliance work.

## 4. Guest journey

1. **Discover:** guest describes city, area, cuisine, budget, dietary needs and party size in natural language.
2. **Recommend:** the agent calls search/recommendation tools and explains the returned matches.
3. **Check:** availability is checked against the current inventory store for a selected date, time and party size.
4. **Clarify:** missing booking details are requested; the agent must not guess.
5. **Confirm:** the assistant summarises outlet, date, time, party size and guest name.
6. **Commit:** only after explicit guest confirmation does the system create the reservation and return a code.
7. **Manage:** guest can retrieve or cancel a reservation by code. Cancellation releases the table slot.

## 5. Technical solution and current implementation

| Capability | v1.0 status |
|---|---|
| Streamlit conversational frontend | Implemented |
| LLM-led intent/tool selection via OpenAI-compatible function calling | Implemented in live mode; requires configured provider |
| Deterministic offline fallback | Implemented; limited phrase matching and clearly labelled as mock |
| Search across 60 synthetic outlets | Implemented |
| Explainable recommendations | Implemented with deterministic scoring |
| Availability and alternative-slot lookup | Implemented against local SQLite inventory |
| Explicit confirmation before booking | Implemented in the agent and dispatch path |
| Double-booking prevention | Implemented with a partial UNIQUE index in SQLite |
| Reservation lookup and cancellation | Implemented |
| MCP-compatible tools interface | Implemented for JSON-RPC stdio tools subset |
| Live POS/table inventory | Not implemented |
| WhatsApp, voice and guaranteed multilingual support | Not implemented |
| Waitlist, reminders, no-show recovery, payments and booking modification | Not implemented |
| Live LLM quality evaluation and production monitoring | Not implemented |

The live agent uses tool schemas and an LLM API; the application validates arguments and performs database operations. The offline mock is not an LLM and should not be represented as one. MCP support is limited to the tools subset over stdio, not full MCP feature coverage.

## 6. Success metrics for a pilot

Establish a baseline before rollout and compare pilot outlets with a suitable control group. Suggested KPIs:

- **Containment:** percentage of eligible requests completed without staff intervention.
- **Booking conversion:** completed reservations divided by qualified reservation requests.
- **Time to book:** median and P95 elapsed time from first request to confirmed booking.
- **Availability accuracy:** sampled agreement between displayed availability and outlet/POS truth.
- **Tool-call success:** valid tool calls and successful transaction completion.
- **Double-booking rate:** target zero system-attributable duplicate confirmed reservations.
- **Cancellation recovery:** share of released slots rebooked before service time.
- **Guest experience:** post-booking CSAT and complaint rate.
- **Operational impact:** peak-hour phone volume and staff time spent on routine reservation handling.
- **Reliability and cost:** P95 latency, escalation rate, provider errors and cost per completed booking.

Targets should be set after baseline measurement; targets in a proposal are not achieved results.

## 7. Illustrative ROI model (assumptions only)

Example sizing model for a hypothetical 60-outlet chain:

- 25 reservation enquiries per outlet per day.
- 40% of enquiries are assumed lost or abandoned.
- Average spend per table: ₹2,450.
- Contribution margin: 30%, or ₹735 per incremental booking.
- Capture scenarios apply to the assumed lost demand; no uplift is claimed as measured.

| Share of lost demand recovered | Incremental bookings/day | Monthly contribution (30 days) |
|---:|---:|---:|
| 5% | 30 | ₹6.62 lakh |
| 10% | 60 | ₹13.23 lakh |
| 20% | 120 | ₹26.46 lakh |
| 50% | 300 | ₹66.15 lakh |

Formula: outlets × enquiries/outlet/day × lost-demand share × capture rate × contribution per booking × 30 days.

This simplified model excludes implementation, support, model/API, messaging, payment, marketing and integration costs. It also excludes staff-time redeployment as a cash saving and excludes no-show recovery to avoid double counting. Actual ROI requires pilot data, incremental-booking attribution and a full cost model.

## 8. Delivery roadmap

**Phase 1 — Prototype (v1.0):** synthetic inventory, web chat, tool-calling agent, confirmation gate, SQLite booking integrity, MCP tools subset, offline tests/evaluation.

**Phase 2 — Controlled pilot:** connect an authoritative POS/table inventory source; add authentication, audit logging, privacy controls, human escalation, operational dashboards and live-model evaluations. Validate availability accuracy and failure recovery before expanding.

**Phase 3 — Guest channels and recovery:** add WhatsApp and voice, language-specific testing, reminders, waitlist and cancellation recovery. Roll out gradually with control groups.

**Phase 4 — Intelligence and expansion:** demand forecasting, repeat-guest features and pre-orders; consider adjacent appointment verticals only after validating the restaurant workflow.

## 9. Risks and governance

- **Inventory mismatch:** POS synchronisation and reconciliation are prerequisites for claiming live availability.
- **Hallucinated or malformed tool arguments:** validate all inputs, use tool results as the source of truth, and abstain when details are missing.
- **Accidental booking:** preserve the explicit confirmation gate and audit every state-changing action.
- **Privacy/security:** minimise guest data, restrict access, define retention, protect API keys and avoid storing sensitive payment data.
- **Model/provider variability:** run regression evaluations per model and provider; monitor tool-call validity, latency and cost.
- **Operational adoption:** provide staff escalation and clear ownership for exceptions.
- **Overstated ROI:** label assumptions, use control groups and report measured outcomes separately from projections.

## 10. Competitive positioning

The proposed differentiation is not simply a chatbot. It is a transactional workflow with structured tools, explainable recommendations, explicit confirmation, and database-level reservation integrity. The MCP-compatible interface makes the same tools reusable by other agent clients. These are prototype design choices; commercial differentiation must be validated against incumbent reservation platforms and restaurant workflows.

## 11. Version 1.0 acceptance checklist

- A clean clone installs with the documented requirements.
- Offline test suite and scripted mock evaluation pass.
- Demo shows recommendation, availability, confirmation, reservation code and cancellation.
- No API keys, real guest data or local database files are committed.
- Repository is made private before sharing with reviewers.
