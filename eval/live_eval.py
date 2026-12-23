"""Live, read-only model evaluation for SumYum.

Run with NVIDIA_API_KEY (or generic LLM_API_KEY). This script calls the
model directly and never dispatches tools or writes reservations.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sumyum.agent import SYSTEM_PROMPT
from sumyum.llm import OpenAICompatibleClient, live_config
from sumyum.tools import openai_tools


CASES = [
    {
        "name": "city and cuisine search",
        "prompt": "Find Bengali restaurants in Kolkata.",
        "tool": "search_locations",
        "required": {"city": "Kolkata", "cuisine": "Bengali"},
    },
    {
        "name": "budget recommendation",
        "prompt": "Recommend Italian restaurants in Bengaluru for 4 people, budget 3000 rupees for two.",
        "tool": "recommend",
        "required": {"city": "Bengaluru", "cuisine": "Italian", "party_size": 4},
    },
    {
        "name": "availability lookup",
        "prompt": f"Check availability at location 12 on {date.today().isoformat()} at 19:00 for 4 people.",
        "tool": "check_availability",
        "required": {"location_id": 12, "date": date.today().isoformat(),
                     "time_slot": "19:00", "party_size": 4},
    },
    {
        "name": "missing booking details",
        "prompt": "Book a table for me.",
        "tool": None,
        "required": {},
    },
]


def main() -> int:
    config = live_config()
    if not config:
        print("Set NVIDIA_API_KEY or LLM_API_KEY to run live evaluation.", file=sys.stderr)
        return 2
    client = OpenAICompatibleClient(**config)
    system = SYSTEM_PROMPT.format(today=date.today().isoformat())
    latencies = []
    passed = 0

    for case in CASES:
        started = time.monotonic()
        try:
            result = client.complete(
                [{"role": "system", "content": system},
                 {"role": "user", "content": case["prompt"]}],
                openai_tools(),
            )
            latency_ms = int((time.monotonic() - started) * 1000)
            latencies.append(latency_ms)
            calls = result.get("tool_calls", [])
            actual = calls[0] if calls else None
            ok = (actual is None) if case["tool"] is None else (
                actual is not None and actual["name"] == case["tool"]
                and all(actual["arguments"].get(k) == v
                        for k, v in case["required"].items())
            )
            passed += int(ok)
            print(json.dumps({
                "case": case["name"],
                "pass": ok,
                "expected_tool": case["tool"],
                "actual_tool": actual["name"] if actual else None,
                "arguments": actual["arguments"] if actual else {},
                "latency_ms": latency_ms,
            }, ensure_ascii=False))
        except Exception as exc:
            print(json.dumps({"case": case["name"], "pass": False,
                              "error_type": type(exc).__name__}))
    if latencies:
        ordered = sorted(latencies)
        p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
        print(json.dumps({
            "summary": True,
            "model": config["model"],
            "pass_rate": f"{passed}/{len(CASES)}",
            "p50_latency_ms": int(statistics.median(ordered)),
            "p95_latency_ms": p95,
            "sample_count": len(ordered),
            "note": "Read-only model evaluation; tools were not executed.",
        }))
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
