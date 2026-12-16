"""Voice-to-text (VTT) provider protocol scaffolded for v2 hands-free practice."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from rfb.models import TranscriptResult


@runtime_checkable
class SpeechToTextProvider(Protocol):
    """Protocol for v2 Speech-to-Text backends.

    Planned v2 implementations:
    - Local ``faster-whisper`` / ``whisper.cpp`` managed via Pixi
    - OpenAI Whisper API (``/v1/audio/transcriptions``)
    - Browser-side Web Speech API adapter (``VoiceInputAdapter`` on frontend)
    """

    async def transcribe(
        self,
        audio_bytes: bytes,
        mime_type: str,
        language: str | None = None,
    ) -> TranscriptResult:
        """Transcribe recorded audio bytes into text."""
        ...
