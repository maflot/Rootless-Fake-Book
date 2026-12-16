"""Multipart lead-sheet image upload and SSE transcription routes."""

from __future__ import annotations

import json
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

from rfb.events import EventBus
from rfb.importer import (
    ALLOWED_CHAPTERS,
    ImageTooLargeError,
    run_image_import,
    stage_import_image,
    validate_image_bytes,
)
from rfb.llm.router import ProviderRouter

router = APIRouter(tags=["imports"])


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/import/image")
async def import_lead_sheet_image(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    chapter: str = Form(default="standards"),
    instructions: str = Form(default=""),
    provider: str | None = Form(default=None),
    model: str | None = Form(default=None),
) -> StreamingResponse:
    """Accept PNG/JPEG/WebP lead sheet, stream SSE progress, and render SVG + regions."""
    chapter_norm = chapter.strip().lower() or "standards"
    if chapter_norm not in ALLOWED_CHAPTERS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid chapter '{chapter}'. Expected one of {sorted(ALLOWED_CHAPTERS)}.",
        )

    raw_bytes = await file.read()
    try:
        mime_type, ext = validate_image_bytes(
            raw_bytes, content_type=file.content_type, filename=file.filename
        )
    except ImageTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cfg = request.app.state.config
    event_bus: EventBus = request.app.state.event_bus
    provider_router: ProviderRouter = request.app.state.provider_router

    stem = Path(file.filename or "imported_lead_sheet").stem
    import_id, img_path = stage_import_image(cfg, raw_bytes, ext, stem)

    async def stream() -> AsyncIterator[str]:
        succeeded = False
        try:
            async for ev_name, payload in run_image_import(
                cfg,
                provider_router,
                event_bus,
                import_id=import_id,
                image_path=img_path,
                mime_type=mime_type,
                chapter=chapter_norm,
                instructions=instructions,
                filename_stem=stem,
                provider_id=provider,
                model=model,
            ):
                if ev_name == "ready":
                    succeeded = True
                yield _sse_event(ev_name, payload)
        except Exception as exc:
            yield _sse_event("error", {"message": str(exc)})
        finally:
            if not succeeded:
                # Remove failed partial directory only if no compiled sheet exists yet.
                meta_file = img_path.parent / "meta.json"
                if not meta_file.is_file():
                    shutil.rmtree(img_path.parent, ignore_errors=True)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
