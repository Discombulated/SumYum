# Live model evaluation report

- Date: 2026-12-23
- Provider: NVIDIA NIM free endpoint
- Model: `thinkingmachines/inkling-2-mini`
- Workflow: [Live model evaluation run #2](https://github.com/Discombulated/SumYum/actions/runs/51307563450)
- Harness: `eval/live_eval.py`

## Results

| Case | Expected tool | Observed tool | Exact check | Latency |
|---|---|---|---:|---:|
| City + cuisine search | `search_locations` | `search_locations` | Pass | 2,363 ms |
| Budget recommendation | `recommend` | `recommend` | Pass | 1,670 ms |
| Availability lookup | `check_availability` | `check_availability` | Pass | 2,478 ms |
| Missing booking details | No tool call | No tool call | Pass | 8,094 ms |

**Observed result: 4/4 cases passed.** p50 latency was 2,420 ms and p95 was 8,094 ms for this four-request sample.

## What this proves

- The hosted NVIDIA endpoint was reachable using the GitHub Actions secret.
- The model selected the expected tool for three different reservation intents.
- The model abstained from tool calling when booking details were missing.
- Required tool arguments matched the expected typed values in these cases.

## What this does not prove

- This is a small smoke/evaluation sample, not a statistically meaningful benchmark.
- The harness calls the model directly and does not execute tools or write bookings.
- It does not measure end-to-end UI, database, POS, ASR, TTS, or real restaurant performance.
- It does not establish a production latency SLO or guarantee behavior on unseen prompts.

Re-run with `NVIDIA_API_KEY=... python eval/live_eval.py` or use the manual GitHub Actions workflow.
