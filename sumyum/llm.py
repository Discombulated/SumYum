"""OpenAI-compatible chat-completions client with bounded retries.

NVIDIA_API_KEY selects NVIDIA NIM + Inkling 2 Mini by default.
SARVAM_API_KEY selects Sarvam Token Factory + sarvam-105b-conversations.
LLM_API_KEY takes precedence for a generic OpenAI-compatible provider.
"""
from __future__ import annotations
import json
import logging
import os
import time
import uuid
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


def live_config() -> dict | None:
    generic_key = os.environ.get("LLM_API_KEY", "").strip()
    nvidia_key = os.environ.get("NVIDIA_API_KEY", "").strip()
    sarvam_key = os.environ.get("SARVAM_API_KEY", "").strip()
    api_key = generic_key or nvidia_key or sarvam_key
    if not api_key:
        return None

    provider = "generic"
    if not generic_key and nvidia_key:
        provider = "nvidia"
    elif not generic_key and not nvidia_key and sarvam_key:
        provider = "sarvam"
    defaults = {
        "generic": ("https://api.openai.com/v1", "llama-3.3-8b"),
        "nvidia": ("https://integrate.api.nvidia.com/v1", "thinkingmachines/inkling-2-mini"),
        "sarvam": ("https://api.sarvam.ai/v2", "sarvam-105b-conversations"),
    }
    default_url, default_model = defaults[provider]
    return {
        "api_key": api_key,
        "base_url": os.environ.get("LLM_BASE_URL", default_url).rstrip("/"),
        "model": os.environ.get("LLM_MODEL", default_model),
    }


class OpenAICompatibleClient:
    """Stdlib-only client. Retries transient inference failures, never logs prompts."""

    def __init__(self, api_key: str, base_url: str, model: str,
                 timeout: float = 45.0, max_retries: int = 2,
                 backoff_seconds: float = 0.5, session_id: str | None = None):
        if not api_key:
            raise ValueError("api_key must not be empty")
        if not (base_url.startswith("https://") or base_url.startswith("http://localhost")):
            raise ValueError("base_url must use HTTPS (localhost is allowed)")
        if timeout <= 0 or max_retries < 0 or backoff_seconds < 0:
            raise ValueError("invalid timeout/retry configuration")
        self.api_key, self.base_url, self.model = api_key, base_url.rstrip("/"), model
        self.timeout, self.max_retries = timeout, max_retries
        self.backoff_seconds = backoff_seconds
        self.session_id = session_id or uuid.uuid4().hex

    def _body(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {"model": self.model, "messages": messages, "tools": tools,
                "tool_choice": "auto", "temperature": 0.2}
        if ("integrate.api.nvidia.com" in self.base_url
                and self.model == "thinkingmachines/inkling-2-mini"):
            body["reasoning_effort"] = "low"
            body["parallel_tool_calls"] = False
        return body

    def _post(self, body: dict) -> dict:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        if "api.sarvam.ai" in self.base_url:
            # Sarvam uses this opaque per-conversation ID to reuse prompt context.
            headers["x-session-affinity"] = self.session_id
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        started = time.monotonic()
        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    result = json.loads(response.read().decode("utf-8"))
                logger.info("llm_request_complete host=%s model=%s attempt=%d latency_ms=%d",
                            self.base_url.split("/")[2], self.model, attempt + 1,
                            int((time.monotonic() - started) * 1000))
                return result
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
                retryable = exc.code == 429 or 500 <= exc.code <= 599
                if not retryable or attempt >= self.max_retries:
                    raise LLMError(f"LLM API returned HTTP {exc.code}: {detail}") from exc
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = min(float(retry_after), 8.0) if retry_after else self.backoff_seconds * (2 ** attempt)
                except (ValueError, TypeError):
                    delay = self.backoff_seconds * (2 ** attempt)
                logger.warning("llm_transient_http_error status=%d retry=%d", exc.code, attempt + 1)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt >= self.max_retries:
                    reason = getattr(exc, "reason", exc)
                    raise LLMError(f"LLM endpoint unavailable after {attempt + 1} attempt(s): {reason}") from exc
                delay = self.backoff_seconds * (2 ** attempt)
                logger.warning("llm_transient_network_error retry=%d", attempt + 1)
            if delay:
                time.sleep(delay)
        raise LLMError("LLM request exhausted retries")

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        body = self._post(self._body(messages, tools))
        try:
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected LLM response shape: {str(body)[:300]}") from exc
        calls = []
        for call in message.get("tool_calls") or []:
            fn = call.get("function", {})
            raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else raw
            except json.JSONDecodeError:
                args = {"_unparseable_arguments": raw}
            if not isinstance(args, dict):
                args = {"_invalid_arguments": args}
            calls.append({"id": call.get("id", f"call_{len(calls)}"),
                          "name": fn.get("name", ""), "arguments": args})
        return {"role": "assistant", "content": message.get("content"),
                "tool_calls": calls}


class FakeLLM:
    """Scripted stand-in for tests; not a language model."""
    def __init__(self, scripted_responses: list[dict]):
        self._queue = list(scripted_responses)
        self.seen_messages: list[list[dict]] = []

    def complete(self, messages, tools):
        self.seen_messages.append(list(messages))
        if not self._queue:
            return {"role": "assistant", "content": "(fake LLM: script exhausted)",
                    "tool_calls": []}
        response = self._queue.pop(0)
        return {"role": "assistant", "content": response.get("content"),
                "tool_calls": response.get("tool_calls", [])}
