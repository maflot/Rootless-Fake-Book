"""API routes for agent-generated LilyPond sheets and live SSE events."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse

from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.mcp_server.sheets import (
    get_generated_sheet,
    list_generated_sheets,
    patch_generated_sheet,
    save_generated_sheet_to_library,
)
from rfb.models import (
    GeneratedSheetInfo,
    GeneratedSheetPatchRequest,
    GeneratedSheetSaveRequest,
    GeneratedSheetSaveResponse,
    RegionsDocument,
)

router = APIRouter(tags=["generated"])


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/events")
async def stream_events(request: Request) -> StreamingResponse:
    """Global Server-Sent Events stream for live sheet and catalog updates."""
    event_bus: EventBus = request.app.state.event_bus

    async def generator() -> AsyncIterator[str]:
        async with event_bus.subscribe() as queue:
            yield ": connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield _sse_event(item["event"], item["data"])
                except TimeoutError:
                    yield ": keepalive\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/generated", response_model=list[GeneratedSheetInfo])
async def get_generated_list(request: Request) -> list[GeneratedSheetInfo]:
    return list_generated_sheets(request.app.state.config)


@router.get("/generated/{sheet_id}", response_model=GeneratedSheetInfo)
async def get_generated_detail(sheet_id: str, request: Request) -> GeneratedSheetInfo:
    info = get_generated_sheet(request.app.state.config, sheet_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Generated sheet not found: {sheet_id}")
    return info


@router.get("/generated/{sheet_id}/pages/{page_num}.svg")
async def get_generated_svg(sheet_id: str, page_num: int, request: Request) -> FileResponse:
    if page_num < 1:
        raise HTTPException(status_code=400, detail="Page number must be >= 1")
    cfg = request.app.state.config
    info = get_generated_sheet(cfg, sheet_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Generated sheet not found: {sheet_id}")
    svg_path = (cfg.generated_dir / sheet_id / f"page-{page_num}.svg").resolve()
    if not svg_path.is_relative_to(cfg.generated_dir) or not svg_path.is_file():
        raise HTTPException(
            status_code=404, detail=f"SVG page {page_num} not found for '{sheet_id}'"
        )
    return FileResponse(
        svg_path,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


_SOURCE_IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


@router.get("/generated/{sheet_id}/source")
async def get_generated_source(sheet_id: str, request: Request):
    """Serve staged source image when imported from an image, else raw ``sheet.ily``."""
    cfg = request.app.state.config
    info = get_generated_sheet(cfg, sheet_id)
    sheet_dir = (cfg.generated_dir / sheet_id).resolve()
    if info is None and not sheet_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Generated sheet not found: {sheet_id}")
    if not sheet_dir.is_relative_to(cfg.generated_dir):
        raise HTTPException(status_code=400, detail="Invalid sheet path")

    for ext, mime in _SOURCE_IMAGE_MIME.items():
        img_path = (sheet_dir / f"source{ext}").resolve()
        if img_path.is_relative_to(cfg.generated_dir) and img_path.is_file():
            return FileResponse(img_path, media_type=mime)

    ily_path = (sheet_dir / "sheet.ily").resolve()
    if not ily_path.is_relative_to(cfg.generated_dir) or not ily_path.is_file():
        raise HTTPException(status_code=404, detail="Source file not found")
    return PlainTextResponse(ily_path.read_text(encoding="utf-8"))


@router.get("/generated/{sheet_id}/lilypond", response_class=PlainTextResponse)
async def get_generated_lilypond(sheet_id: str, request: Request) -> PlainTextResponse:
    cfg = request.app.state.config
    info = get_generated_sheet(cfg, sheet_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Generated sheet not found: {sheet_id}")
    ily_path = (cfg.generated_dir / sheet_id / "sheet.ily").resolve()
    if not ily_path.is_relative_to(cfg.generated_dir) or not ily_path.is_file():
        raise HTTPException(status_code=404, detail="Source .ily not found")
    return PlainTextResponse(ily_path.read_text(encoding="utf-8"))


@router.post("/generated/{sheet_id}/patch")
async def patch_generated_sheet_route(
    sheet_id: str, payload: GeneratedSheetPatchRequest, request: Request
) -> dict:
    cfg = request.app.state.config
    event_bus: EventBus = request.app.state.event_bus
    res = patch_generated_sheet(
        cfg,
        sheet_id=sheet_id,
        updated_lilypond_body=payload.updated_lilypond_body,
        title=payload.title,
        subtitle=payload.subtitle,
        event_bus=event_bus,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=str(res.get("errors", "Patch failed")))
    return res


@router.get("/generated/{sheet_id}/regions", response_model=RegionsDocument)
async def get_generated_regions(sheet_id: str, request: Request) -> JSONResponse:
    """Return normalized bar/system regions for a generated scratch sheet."""
    cfg = request.app.state.config
    info = get_generated_sheet(cfg, sheet_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"Generated sheet not found: {sheet_id}")
    regions_path = (cfg.generated_dir / sheet_id / "regions.json").resolve()
    if not regions_path.is_relative_to(cfg.generated_dir) or not regions_path.is_file():
        return JSONResponse({"pages": []})
    return JSONResponse(content=json.loads(regions_path.read_text(encoding="utf-8")))


@router.post("/generated/notify")
async def notify_generated_sheet(
    info: GeneratedSheetInfo, request: Request
) -> dict[str, bool]:
    """Receive push notification from an external ``rfb-mcp`` stdio process."""
    event_bus: EventBus = request.app.state.event_bus
    event_bus.publish("sheet_rendered", info.model_dump())
    return {"ok": True}


@router.post("/generated/{sheet_id}/save", response_model=GeneratedSheetSaveResponse)
async def save_generated_sheet(
    sheet_id: str, payload: GeneratedSheetSaveRequest, request: Request
) -> GeneratedSheetSaveResponse:
    cfg = request.app.state.config
    catalog: LibraryCatalog = request.app.state.catalog
    event_bus: EventBus = request.app.state.event_bus
    try:
        res = save_generated_sheet_to_library(
            cfg,
            catalog,
            sheet_id=sheet_id,
            destination=payload.destination,
            filename=payload.filename,
            append_to_piece_id=payload.append_to_piece_id,
            event_bus=event_bus,
        )
        return GeneratedSheetSaveResponse(**res)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
