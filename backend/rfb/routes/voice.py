"""Voice-to-text API routes (v2 scaffold)."""

from __future__ import annotations

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from rfb.models import VoiceCapabilities

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/capabilities", response_model=VoiceCapabilities)
async def voice_capabilities() -> VoiceCapabilities:
    return VoiceCapabilities(voice_enabled=False)


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),  # noqa: B008
    language: str | None = None,
) -> JSONResponse:
    del file, language
    return JSONResponse(
        status_code=501,
        content={
            "detail": (
                "Speech-to-text transcription is not implemented in v1. "
                "See backend/rfb/voice/base.py and README.md for v2 Whisper/Web Speech integration."
            ),
            "voice_enabled": False,
        },
    )
