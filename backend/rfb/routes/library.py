"""Library, score rendering, and musical context API routes."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from rfb.library.catalog import LibraryCatalog
from rfb.library.context import build_musical_context
from rfb.models import (
    CatalogResponse,
    MusicalContextResponse,
    PieceDetail,
    RegionsDocument,
    RenderResult,
)
from rfb.renderer.lilypond_svg import LilyPondRenderer, compute_render_sha256, load_cached_manifest

router = APIRouter(tags=["library"])


def _get_catalog(request: Request) -> LibraryCatalog:
    return request.app.state.catalog


def _get_renderer(request: Request) -> LilyPondRenderer:
    return request.app.state.renderer


@router.get("/catalog", response_model=CatalogResponse)
async def get_catalog(request: Request) -> CatalogResponse:
    return _get_catalog(request).list_catalog()


@router.post("/library/refresh", response_model=CatalogResponse)
async def refresh_library(request: Request) -> CatalogResponse:
    catalog = _get_catalog(request)
    catalog.refresh()
    return catalog.list_catalog()


@router.get("/pieces/{piece_id}", response_model=PieceDetail)
async def get_piece(piece_id: str, request: Request) -> PieceDetail:
    detail = _get_catalog(request).get_piece_detail(piece_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Piece not found: {piece_id}")
    return detail


@router.get("/pieces/{piece_id}/context", response_model=MusicalContextResponse)
async def get_piece_context(
    piece_id: str,
    request: Request,
    mode: Literal["off", "chords", "full"] = Query(default="chords"),
    active_view_index: int | None = Query(default=None),
) -> MusicalContextResponse:
    record = _get_catalog(request).get_record(piece_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Piece not found: {piece_id}")
    text = build_musical_context(record, mode=mode, active_view_index=active_view_index)
    return MusicalContextResponse(piece_id=piece_id, mode=mode, context_text=text)


@router.post("/pieces/{piece_id}/render", response_model=RenderResult)
async def render_piece(piece_id: str, request: Request) -> RenderResult:
    catalog = _get_catalog(request)
    record = catalog.get_record(piece_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Piece not found: {piece_id}")
    if record.summary.source_type != "lilypond":
        raise HTTPException(
            status_code=400,
            detail=f"Piece '{piece_id}' is a PDF source and does not require LilyPond rendering.",
        )

    renderer = _get_renderer(request)
    views = record.parsed.views if record.parsed else []
    try:
        return await renderer.render_piece(piece_id, record.source_path, views)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/pieces/{piece_id}/pages/{page_num}.svg")
async def get_rendered_svg_page(piece_id: str, page_num: int, request: Request) -> FileResponse:
    if page_num < 1:
        raise HTTPException(status_code=400, detail="Page number must be >= 1")
    catalog = _get_catalog(request)
    record = catalog.get_record(piece_id)
    if record is None or record.summary.source_type != "lilypond":
        raise HTTPException(status_code=404, detail=f"LilyPond piece not found: {piece_id}")

    config = request.app.state.config
    sha = compute_render_sha256(record.source_path, config.library_dir)
    manifest = load_cached_manifest(config.cache_dir, piece_id, sha)
    if manifest is None:
        views = record.parsed.views if record.parsed else []
        await _get_renderer(request).render_piece(piece_id, record.source_path, views)

    svg_path = config.cache_dir / record.summary.id / sha / f"page-{page_num}.svg"
    if not svg_path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"SVG page {page_num} not found for '{piece_id}'",
        )
    return FileResponse(
        svg_path,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "public, max-age=86400",
            "ETag": f'"{sha}-{page_num}"',
        },
    )


@router.get("/pieces/{piece_id}/regions", response_model=RegionsDocument)
async def get_piece_regions(piece_id: str, request: Request) -> JSONResponse:
    """Return normalized bar/system bounding boxes matching compiled SVG pages."""
    catalog = _get_catalog(request)
    record = catalog.get_record(piece_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Piece not found: {piece_id}")
    if record.summary.source_type != "lilypond":
        return JSONResponse({"pages": []})

    config = request.app.state.config
    cache_id = record.summary.id
    sha = compute_render_sha256(record.source_path, config.library_dir)
    regions_path = config.cache_dir / cache_id / sha / "regions.json"
    if load_cached_manifest(config.cache_dir, cache_id, sha) is None or not regions_path.is_file():
        views = record.parsed.views if record.parsed else []
        await _get_renderer(request).render_piece(cache_id, record.source_path, views)

    if not regions_path.is_file():
        return JSONResponse({"pages": []})

    return JSONResponse(
        content=json.loads(regions_path.read_text(encoding="utf-8")),
        headers={
            "Cache-Control": "public, max-age=86400",
            "ETag": f'"{sha}-regions"',
        },
    )


@router.get("/pieces/{piece_id}/pdf")
async def get_piece_pdf(piece_id: str, request: Request) -> FileResponse:
    record = _get_catalog(request).get_record(piece_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Piece not found: {piece_id}")
    pdf_path = record.fallback_pdf_path
    if pdf_path is None or not pdf_path.is_file():
        raise HTTPException(status_code=404, detail=f"No PDF available for '{piece_id}'")
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{pdf_path.name}"'},
    )
