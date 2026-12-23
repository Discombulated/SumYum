"""LLM clients.

Live mode: any OpenAI-compatible chat-completions endpoint with tool
calling, configured purely from environment variables:

    LLM_API_KEY   (required for live mode)
    LLM_BASE_URL  (default https://api.openai.com/v1; point this at a
                   provider that serves a Llama 3.3 8B model, e.g. a
                   hosted inference API or a local vLLM/Ollama server)
    LLM_MODEL     (default "llama-3.3-8b"; set to the exact model id your
                   provider uses, e.g. "meta-llama/Llama-3.3-8B-Instruct")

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
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        return None
    return {
        "api_key": api_key,
        "base_url": os.environ.get("LLM_BASE_URL",
                                   "https://api.openai.com/v1").rstrip("/"),
        "model": os.environ.get("LLM_MODEL", "llama-3.3-8b"),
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
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.2,
        }).encode()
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
