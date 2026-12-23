"""Sarvam speech and voice-cloning adapters for SumYum.

Uses Sarvam Saaras v4 for speech recognition and Instant Voice Cloning
(Beta) for spoken replies. The SDK is imported lazily so offline mode
and the core reservation agent remain dependency-light.
"""
from __future__ import annotations

import io
import os


class SarvamVoiceError(RuntimeError):
    """A safe, user-facing voice integration error."""


def _field(value, name, default=None):
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


class SarvamVoiceClient:
    def __init__(self, api_key: str | None = None):
        self.api_key = (api_key or os.environ.get("SARVAM_API_KEY", "")).strip()
        if not self.api_key:
            raise SarvamVoiceError("Set SARVAM_API_KEY to enable Sarvam voice features.")
        try:
            from sarvamai import SarvamAI
        except ImportError as exc:
            raise SarvamVoiceError(
                "Sarvam SDK is missing. Install dependencies with: pip install -r requirements.txt"
            ) from exc
        self.client = SarvamAI(api_subscription_key=self.api_key)

    @staticmethod
    def _audio_file(audio: bytes, filename: str = "recording.wav"):
        if not audio:
            raise SarvamVoiceError("The recording is empty. Please record again.")
        file_obj = io.BytesIO(audio)
        file_obj.name = filename
        return file_obj

    def transcribe(self, audio: bytes, mode: str = "codemix") -> tuple[str, str | None]:
        try:
            response = self.client.speech_to_text.transcribe(
                file=self._audio_file(audio),
                model="saaras:v4",
                mode=mode,
            )
        except Exception as exc:
            raise SarvamVoiceError(f"Sarvam speech recognition failed: {exc}") from exc
        transcript = _field(response, "transcript", "")
        language = _field(response, "language_code")
        if not transcript:
            raise SarvamVoiceError("Sarvam could not detect speech. Please try again.")
        return transcript, language

    def create_voice(self, reference_audio: bytes, name: str = "SumYum owner voice",
                    language: str = "en-IN") -> str:
        try:
            response = self.client.voice_cloning.create_voice(
                file=self._audio_file(reference_audio),
                name=name,
                language=language,
            )
        except Exception as exc:
            raise SarvamVoiceError(f"Could not create your voice clone: {exc}") from exc
        data = _field(response, "data", response)
        voice_id = _field(data, "voice_id")
        if not voice_id:
            raise SarvamVoiceError("Sarvam did not return a voice ID.")
        return voice_id

    def speak(self, text: str, voice_id: str, language: str | None = None) -> bytes:
        if not voice_id:
            raise SarvamVoiceError("Create or configure a cloned voice first.")
        try:
            kwargs = {"voice_id": voice_id, "text": text[:1000]}
            if language:
                kwargs["language_code"] = language
            response = self.client.voice_cloning.convert(**kwargs)
        except Exception as exc:
            raise SarvamVoiceError(f"Sarvam voice generation failed: {exc}") from exc
        import base64
        audio_b64 = _field(response, "audio_b64") or _field(response, "audio")
        if not audio_b64:
            raise SarvamVoiceError("Sarvam returned no audio.")
        try:
            return base64.b64decode(audio_b64)
        except Exception as exc:
            raise SarvamVoiceError("Sarvam returned invalid audio data.") from exc
