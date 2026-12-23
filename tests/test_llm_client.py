"""Unit tests for provider configuration and inference transport resilience."""
import io
import json
import urllib.error
from unittest.mock import patch

import pytest

from sumyum.llm import LLMError, OpenAICompatibleClient, live_config


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def response(tool_calls=None):
    return {"choices": [{"message": {
        "role": "assistant",
        "content": None,
        "tool_calls": tool_calls or [],
    }}]}


def test_nvidia_key_selects_inkling_defaults(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    cfg = live_config()
    assert cfg["api_key"] == "test-secret"
    assert cfg["base_url"] == "https://integrate.api.nvidia.com/v1"
    assert cfg["model"] == "thinkingmachines/inkling-2-mini"


def test_generic_key_takes_precedence(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvidia-secret")
    monkeypatch.setenv("LLM_API_KEY", "generic-secret")
    cfg = live_config()
    assert cfg["api_key"] == "generic-secret"
    assert cfg["base_url"] == "https://api.openai.com/v1"


def test_no_key_means_offline_mode(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert live_config() is None


def test_sarvam_key_selects_token_factory_defaults(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-secret")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    cfg = live_config()
    assert cfg["api_key"] == "sarvam-test-secret"
    assert cfg["base_url"] == "https://api.sarvam.ai/v2"
    assert cfg["model"] == "sarvam-105b-conversations"


def test_nvidia_key_takes_precedence_over_sarvam(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "nvidia-secret")
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-secret")
    assert live_config()["api_key"] == "nvidia-secret"


def test_client_normalises_tool_call_and_sets_nvidia_options():
    client = OpenAICompatibleClient(
        "secret", "https://integrate.api.nvidia.com/v1",
        "thinkingmachines/inkling-2-mini", max_retries=0,
    )
    tool_call = {"id": "call_1", "type": "function", "function": {
        "name": "search_locations",
        "arguments": '{"city":"Kolkata","party_size":2}',
    }}
    with patch("urllib.request.urlopen", return_value=FakeResponse(response([tool_call]))) as mocked:
        result = client.complete([{"role": "user", "content": "Find food"}], [])
    assert result["tool_calls"][0]["name"] == "search_locations"
    assert result["tool_calls"][0]["arguments"] == {"city": "Kolkata", "party_size": 2}
    sent = json.loads(mocked.call_args.args[0].data)
    assert sent["reasoning_effort"] == "low"
    assert sent["parallel_tool_calls"] is False


def test_sarvam_session_affinity_is_stable_and_opaque():
    client = OpenAICompatibleClient(
        "secret", "https://api.sarvam.ai/v2", "sarvam-105b-conversations",
        max_retries=0, session_id="opaque-session-123",
    )
    with patch("urllib.request.urlopen", return_value=FakeResponse(response())) as mocked:
        client.complete([{"role": "user", "content": "hello"}], [])
        client.complete([{"role": "user", "content": "again"}], [])
    first = mocked.call_args_list[0].args[0].get_header("X-session-affinity")
    second = mocked.call_args_list[1].args[0].get_header("X-session-affinity")
    assert first == second == "opaque-session-123"


def test_transient_http_error_retries_then_succeeds():
    client = OpenAICompatibleClient(
        "secret", "https://api.example.com/v1", "small-model",
        max_retries=1, backoff_seconds=0,
    )
    error = urllib.error.HTTPError(
        "https://api.example.com/v1/chat/completions", 503, "busy",
        {"Retry-After": "0"}, io.BytesIO(b"temporarily unavailable"),
    )
    with patch("urllib.request.urlopen", side_effect=[error, FakeResponse(response())]) as mocked:
        result = client.complete([{"role": "user", "content": "hello"}], [])
    assert result["tool_calls"] == []
    assert mocked.call_count == 2


def test_auth_error_is_not_retried():
    client = OpenAICompatibleClient(
        "secret", "https://api.example.com/v1", "small-model",
        max_retries=3, backoff_seconds=0,
    )
    error = urllib.error.HTTPError(
        "https://api.example.com/v1/chat/completions", 401, "unauthorized",
        {}, io.BytesIO(b"bad credentials"),
    )
    with patch("urllib.request.urlopen", side_effect=error) as mocked:
        with pytest.raises(LLMError, match="HTTP 401"):
            client.complete([{"role": "user", "content": "hello"}], [])
    assert mocked.call_count == 1


def test_rejects_insecure_remote_endpoint():
    with pytest.raises(ValueError, match="HTTPS"):
        OpenAICompatibleClient("secret", "http://api.example.com/v1", "model")
