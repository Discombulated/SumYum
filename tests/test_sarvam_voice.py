"""Offline tests for Sarvam voice adapter boundaries."""
import base64
import sys
import types

import pytest

from sumyum.sarvam_voice import SarvamVoiceClient, SarvamVoiceError


def test_requires_sarvam_key(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with pytest.raises(SarvamVoiceError, match="SARVAM_API_KEY"):
        SarvamVoiceClient()


def test_empty_audio_is_rejected():
    with pytest.raises(SarvamVoiceError, match="empty"):
        SarvamVoiceClient._audio_file(b"")


def test_voice_adapter_calls_saaras_and_returns_transcript(monkeypatch):
    calls = {}
    class Speech:
        def transcribe(self, **kwargs):
            calls.update(kwargs)
            return types.SimpleNamespace(transcript="কলকাতায় টেবিল চাই", language_code="bn-IN")
    class Voice:
        pass
    class FakeSarvam:
        def __init__(self, api_subscription_key):
            self.speech_to_text = Speech()
            self.voice_cloning = Voice()
    monkeypatch.setitem(sys.modules, "sarvamai", types.SimpleNamespace(SarvamAI=FakeSarvam))
    client = SarvamVoiceClient("test-key")
    transcript, language = client.transcribe(b"audio")
    assert transcript == "কলকাতায় টেবিল চাই"
    assert language == "bn-IN"
    assert calls["model"] == "saaras:v4"
    assert calls["mode"] == "codemix"


def test_voice_clone_and_speech_generation(monkeypatch):
    class Voice:
        def create_voice(self, **kwargs):
            assert kwargs["name"] == "SumYum owner voice"
            return types.SimpleNamespace(data=types.SimpleNamespace(voice_id="svc-test"))
        def convert(self, **kwargs):
            assert kwargs["voice_id"] == "svc-test"
            return types.SimpleNamespace(audio_b64=base64.b64encode(b"RIFF-audio").decode())
    class FakeSarvam:
        def __init__(self, api_subscription_key):
            self.voice_cloning = Voice()
            self.speech_to_text = object()
    monkeypatch.setitem(sys.modules, "sarvamai", types.SimpleNamespace(SarvamAI=FakeSarvam))
    client = SarvamVoiceClient("test-key")
    voice_id = client.create_voice(b"reference")
    assert voice_id == "svc-test"
    assert client.speak("Welcome to SumYum", voice_id) == b"RIFF-audio"
