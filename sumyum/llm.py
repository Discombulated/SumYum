"""LLM clients.

Live mode: any OpenAI-compatible chat-completions endpoint with tool
calling, configured purely from environment variables:

    NVIDIA_API_KEY (optional; selects NVIDIA's free Inkling 2 Mini endpoint)
    LLM_API_KEY    (generic provider key; takes precedence over NVIDIA_API_KEY)
    LLM_BASE_URL   (optional; defaults to NVIDIA NIM when NVIDIA_API_KEY is
                    set, otherwise https://api.openai.com/v1)
    LLM_MODEL      (optional; defaults to thinkingmachines/inkling-2-mini
                    for NVIDIA, otherwise llama-3.3-8b)

The LLM decides intent and which tool to call. This module only sends
messages + tool schemas and normalises the response. Stdlib urllib only,
so the core has zero third-party dependencies.

FakeLLM is a scripted stand-in for tests. It is NOT a language model and
its output must never be presented as real LLM output.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


def live_config() -> dict | None:
    """Return live config if an API key is present, else None (mock mode)."""
    generic_key = os.environ.get("LLM_API_KEY", "").strip()
    nvidia_key = os.environ.get("NVIDIA_API_KEY", "").strip()
    api_key = generic_key or nvidia_key
    if not api_key:
        return None
    use_nvidia_defaults = bool(nvidia_key and not generic_key)
    default_base_url = (
        "https://integrate.api.nvidia.com/v1"
        if use_nvidia_defaults else "https://api.openai.com/v1"
    )
    default_model = (
        "thinkingmachines/inkling-2-mini"
        if use_nvidia_defaults else "llama-3.3-8b"
    )
    return {
        "api_key": api_key,
        "base_url": os.environ.get("LLM_BASE_URL", default_base_url).rstrip("/"),
        "model": os.environ.get("LLM_MODEL", default_model),
    }


class OpenAICompatibleClient:
    """Minimal chat-completions client with tool calling, from scratch."""

    def __init__(self, api_key: str, base_url: str, model: str,
                 timeout: float = 60.0):
        self.api_key, self.base_url, self.model = api_key, base_url, model
        self.timeout = timeout

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        """Return a normalised assistant message:
        {"role": "assistant", "content": str|None,
         "tool_calls": [{"id", "name", "arguments": dict}]}"""
        request_body = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.2,
        }
        if "integrate.api.nvidia.com" in self.base_url and self.model == "thinkingmachines/inkling-2-mini":
            request_body["reasoning_effort"] = "low"
            request_body["parallel_tool_calls"] = False
        payload = json.dumps(request_body).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=payload,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                body = json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise LLMError(f"LLM API returned HTTP {exc.code}: {detail}")
        except urllib.error.URLError as exc:
            raise LLMError(f"Could not reach LLM API: {exc.reason}")
        try:
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"Unexpected LLM response shape: {str(body)[:500]}")
        tool_calls = []
        for call in message.get("tool_calls") or []:
            fn = call.get("function", {})
            raw_args = fn.get("arguments") or "{}"
            try:
                arguments = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                arguments = {"_unparseable_arguments": raw_args}
            tool_calls.append({"id": call.get("id", f"call_{len(tool_calls)}"),
                               "name": fn.get("name", ""),
                               "arguments": arguments})
        return {"role": "assistant", "content": message.get("content"),
                "tool_calls": tool_calls}


class FakeLLM:
    """Scripted LLM for tests: returns queued assistant messages in order
    and records what it was sent. Clearly not a real model."""

    def __init__(self, scripted_responses: list[dict]):
        self._queue = list(scripted_responses)
        self.seen_messages: list[list[dict]] = []

    def complete(self, messages, tools):
        self.seen_messages.append(list(messages))
        if not self._queue:
            return {"role": "assistant",
                    "content": "(fake LLM: script exhausted)",
                    "tool_calls": []}
        response = self._queue.pop(0)
        return {"role": "assistant",
                "content": response.get("content"),
                "tool_calls": response.get("tool_calls", [])}
