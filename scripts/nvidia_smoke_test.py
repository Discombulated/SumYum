""""Smoke-test NVIDIA NIM tool calling using a GitHub Actions secret.

This sends synthetic restaurant-search intent only; no guest data is used.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

api_key = os.environ.get("NVIDIA_API_KEY", "").strip()
if not api_key:
    sys.exit("NVIDIA_API_KEY secret is missing or empty.")

url = "https://integrate.api.nvidia.com/v1/chat/completions"
model = "thinkingmachines/inkling-2-mini"
payload = {
    "model": model,
    "messages": [
        {
            "role": "system",
            "content": (
                "You are SumYum, a restaurant reservation assistant. "
                "Use the available tool to search for venues. Do not invent results."
            ),
        },
        {
            "role": "user",
            "content": "Find Italian restaurants in Kolkata for two people tomorrow evening.",
        },
    ],
    "tools": [
        {
            "type": "function",
            "function": {
                "name": "search_locations",
                "description": "Search restaurant locations using city, cuisine, and party size.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string"},
                        "cuisine": {"type": "string"},
                        "party_size": {"type": "integer"},
                    },
                    "required": ["city", "cuisine", "party_size"],
                    "additionalProperties": False,
                },
            },
        }
    ],
    "tool_choice": "required",
    "parallel_tool_calls": False,
    "reasoning_effort": "low",
    "temperature": 0,
    "max_tokens": 512,
    "stream": False,
}
request = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    },
    method="POST",
)

body = None
for attempt in range(1, 4):
    try:
        print(f"NVIDIA request attempt {attempt}/3 (model: {model})...", flush=True)
        with urllib.request.urlopen(request, timeout=180) as response:
            body = json.loads(response.read().decode("utf-8"))
        break
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        retryable = exc.code == 429 or 500 <= exc.code < 600
        if retryable and attempt < 3:
            delay = 15 * attempt
            print(f"NVIDIA returned HTTP {exc.code}; retrying in {delay}s.", flush=True)
            time.sleep(delay)
            continue
        sys.exit(f"NVIDIA API returned HTTP {exc.code}: {detail}")
    except (TimeoutError, OSError, urllib.error.URLError) as exc:
        if attempt < 3:
            delay = 15 * attempt
            print(
                f"NVIDIA request failed ({type(exc).__name__}); retrying in {delay}s.",
                flush=True,
            )
            time.sleep(delay)
            continue
        sys.exit(f"NVIDIA API request failed after 3 attempts: {type(exc).__name__}: {exc}")

if body is None:
    sys.exit("NVIDIA API did not return a response after 3 attempts.")

try:
    message = body["choices"][0]["message"]
except (KeyError, IndexError, TypeError):
    sys.exit(f"Unexpected NVIDIA response shape: {json.dumps(body)[:1000]}")

calls = message.get("tool_calls") or []
if not calls:
    sys.exit(
        "NVIDIA returned no tool call. "
        f"finish_reason={body['choices'][0].get('finish_reason')!r}; "
        f"content={message.get('content')!r}"
    )

call = calls[0]
function = call.get("function", {})
if function.get("name") != "search_locations":
    sys.exit(f"Unexpected tool selected: {function.get('name')!r}")
try:
    args = json.loads(function.get("arguments") or "{}")
except json.JSONDecodeError as exc:
    sys.exit(f"Tool arguments were not valid JSON: {exc}")

if not isinstance(args, dict):
    sys.exit("Tool arguments must be a JSON object.")

print("NVIDIA NIM connectivity: PASS")
print(f"Model: {body.get('model', model)}")
print("Tool calling: PASS")
print(f"Selected tool: {function['name']}")
print("Arguments returned: " + json.dumps(args, sort_keys=True))
print("API key: present (value intentionally not displayed)")
