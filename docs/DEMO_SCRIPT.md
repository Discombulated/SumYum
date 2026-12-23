# SumYum demo walkthrough (about 2 minutes)

## Opening (15 seconds)

"SumYum is a conversational restaurant discovery and reservation agent. The prototype has 60 synthetic restaurant locations across 10 Indian cities. It uses an LLM for intent and tool selection, while deterministic application code validates arguments and the database remains the source of truth."

Show the live-mode banner and the architecture in the README.

## Discovery (25 seconds)

Ask: "Find Bengali restaurants in Kolkata near Park Street."

Explain that the model should choose `search_locations`; it must not invent venues. Show the returned synthetic location records.

## Recommendation (25 seconds)

Ask: "Recommend Italian restaurants in Bengaluru for four people under ₹3,000 for two."

Show the ranked results and human-readable recommendation reasons. Explain that recommendation scoring is deterministic and inspectable.

## Availability and booking safety (35 seconds)

Ask for availability at a location, date, time and party size. Then propose a booking with all required fields.

Pause at the confirmation prompt. Explain that the model cannot commit the reservation itself: the agent intercepts the proposed write and waits for an explicit "yes". Confirm, then show the generated reservation code.

## Cancellation and recovery (20 seconds)

Cancel the reservation using its code. Show that the cancelled reservation releases its table slot. Mention the database uniqueness constraint that protects against double booking.

## Engineering close (20 seconds)

Show the live model evaluation report: four read-only intent/tool-selection cases passed on NVIDIA Inkling 2 Mini, with p50 2.42 s and p95 8.09 s for that small sample. Show the CI tests and the reliability RFC.

Close with limitations: synthetic inventory, SQLite, no live POS, no voice channel in this release. The next milestone is a consent-based Saaras/Bulbul voice interface and integration with real inventory systems.

**Recording rule:** label the data synthetic and distinguish mock-mode tests from live-model evaluation. Never imply the demo is connected to real restaurant inventory.
