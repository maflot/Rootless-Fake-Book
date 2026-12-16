"""Multimodal lead-sheet image validation, transcription, and self-healing compilation."""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from rfb.config import RFBConfig
from rfb.events import EventBus
from rfb.llm.prompts import build_image_transcription_prompt
from rfb.llm.router import ProviderRouter
from rfb.mcp_server.sheets import render_generated_sheet

ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}

ALLOWED_CHAPTERS = frozenset(
    {"standards", "weihnachten", "kinderlieder", "anderes", "practice"}
)

MAX_IMAGE_BYTES = 15 * 1024 * 1024  # 15 MB

_FENCED_LY_RE = re.compile(
    r"```(?:lilypond|ly|ily)?\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)


class ImageTooLargeError(ValueError):
    """Raised when an uploaded lead sheet image exceeds ``MAX_IMAGE_BYTES``."""


def validate_image_bytes(
    data: bytes,
    content_type: str | None = None,
    filename: str | None = None,
) -> tuple[str, str]:
    """Validate uploaded bytes by size, declared content type, and magic signature."""
    if not data:
        raise ValueError("Uploaded image file is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageTooLargeError(
            f"Image size ({len(data) // (1024 * 1024)} MB) exceeds the 15 MB limit."
        )

    ct_norm = (content_type or "").split(";", 1)[0].strip().lower()
    if ct_norm == "image/jpg":
        ct_norm = "image/jpeg"
    if ct_norm and ct_norm != "application/octet-stream" and ct_norm not in ALLOWED_IMAGE_TYPES:
        raise ValueError(
            f"Unsupported content type '{ct_norm}'. Please upload a PNG, JPEG, or WebP image."
        )

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"

    ext_hint = Path(filename or "").suffix.lower()
    raise ValueError(
        f"Invalid image file signature ({ext_hint or ct_norm or 'unknown'}). Upload PNG, JPEG, or WebP."
    )


def extract_lilypond_code(raw_text: str) -> str:
    """Extract clean LilyPond source from a model response."""
    text = (raw_text or "").strip()
    m = _FENCED_LY_RE.search(text)
    if m:
        return m.group(1).strip()

    for marker in ("\\version", "\\bookpart", "\\score"):
        idx = text.find(marker)
        if idx != -1:
            return text[idx:].strip()
    return text


def extract_title_from_lilypond(code: str, fallback: str) -> str:
    """Read ``title = "..."`` from LilyPond header, falling back to cleaned filename."""
    m = re.search(r'\btitle\s*=\s*"((?:[^"\\]|\\.)*)"', code)
    if m:
        title = m.group(1).replace('\\"', '"').strip()
        if title and not title.lower().startswith("untitled"):
            return title
    clean = re.sub(r"[_-]+", " ", fallback).strip()
    return clean.title() if clean else "Imported Lead Sheet"


def stage_import_image(
    config: RFBConfig,
    data: bytes,
    ext: str,
    filename_stem: str,
) -> tuple[str, Path]:
    """Save uploaded image bytes to ``.generated/<import_id>/source.<ext>``."""
    slug = re.sub(r"[^a-z0-9]+", "_", filename_stem.lower()).strip("_")[:28] or "import"
    import_id = f"{slug}-{uuid.uuid4().hex[:6]}"
    gen_dir = config.generated_dir.resolve()
    gen_dir.mkdir(parents=True, exist_ok=True)
    target_dir = (gen_dir / import_id).resolve()
    if not target_dir.is_relative_to(gen_dir):
        raise ValueError("Invalid import directory path.")
    target_dir.mkdir(parents=True, exist_ok=True)
    img_path = target_dir / f"source{ext}"
    img_path.write_bytes(data)
    return import_id, img_path


async def _call_vision_provider(
    provider: Any,
    *,
    image_path: Path,
    mime_type: str,
    prompt: str,
    model: str | None = None,
) -> str:
    if hasattr(provider, "transcribe_image"):
        return await provider.transcribe_image(
            image_path=image_path,
            mime_type=mime_type,
            prompt=prompt,
            model=model,
        )
    raise RuntimeError(
        f"Provider '{getattr(provider, 'id', 'unknown')}' does not support image transcription."
    )


async def run_image_import(
    config: RFBConfig,
    router: ProviderRouter,
    event_bus: EventBus,
    *,
    import_id: str,
    image_path: Path,
    mime_type: str,
    chapter: str,
    instructions: str,
    filename_stem: str,
    provider_id: str | None = None,
    model: str | None = None,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Transcribe an uploaded sheet image to LilyPond with self-healing compilation."""
    prov = router.get_provider(provider_id)
    eff_model = (model if model else router.effective_model(prov.id)) or None
    source_image_url = f"/api/generated/{import_id}/source"
    staged_filename = f"lead_sheet{image_path.suffix.lower() or '.png'}"

    previous_ly: str | None = None
    last_errors: str | None = None
    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        stage = "transcribing" if attempt == 1 else "fixing"
        msg = (
            "Transcribing lead sheet..."
            if attempt == 1
            else f"Fixing LilyPond notation (attempt {attempt}/{max_attempts})..."
        )
        yield (
            "status",
            {
                "stage": stage,
                "import_id": import_id,
                "source_image_url": source_image_url,
                "attempt": attempt,
                "max_attempts": max_attempts,
                "message": msg,
            },
        )

        prompt = build_image_transcription_prompt(
            chapter=chapter,
            instructions=instructions,
            image_filename=staged_filename if prov.id in ("agy", "oauthpy") else None,
            previous_lilypond=previous_ly,
            compile_errors=last_errors,
        )

        raw_response = await _call_vision_provider(
            prov,
            image_path=image_path,
            mime_type=mime_type,
            prompt=prompt,
            model=eff_model,
        )
        ly_code = extract_lilypond_code(raw_response)
        if not ly_code:
            last_errors = "Model returned empty LilyPond output."
            previous_ly = raw_response
            if attempt == max_attempts:
                yield ("error", {"message": last_errors})
                return
            continue

        title = extract_title_from_lilypond(ly_code, filename_stem)
        yield (
            "status",
            {
                "stage": "compiling",
                "import_id": import_id,
                "source_image_url": source_image_url,
                "attempt": attempt,
                "max_attempts": max_attempts,
                "message": "Engraving LilyPond score...",
            },
        )

        # On earlier attempts, fail if bar checks fail so the LLM self-corrects measure beats.
        res = await asyncio.to_thread(
            render_generated_sheet,
            config,
            title=title,
            lilypond_body=ly_code,
            open_in_pane=2,
            sheet_id=import_id,
            chapter=chapter,
            source_image_url=source_image_url,
            fail_on_barcheck=(attempt < max_attempts),
            publish_event=False,
            event_bus=event_bus,
        )

        if res.get("ok"):
            sheet_payload = res["sheet"]
            event_bus.publish("sheet_rendered", sheet_payload)
            yield ("ready", sheet_payload)
            return

        previous_ly = str(res.get("lilypond_source") or ly_code)
        last_errors = str(res.get("errors") or "LilyPond compilation failed.")

    yield (
        "error",
        {
            "message": f"Could not compile transcribed LilyPond after {max_attempts} attempts: {last_errors}",
        },
    )
