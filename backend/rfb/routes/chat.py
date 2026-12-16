"""AI music tutor streaming chat and provider management API routes."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.library.context import (
    build_generated_sheet_context,
    build_musical_context,
    build_selections_context,
    build_tutor_system_prompt,
)
from rfb.llm.router import ProviderRouter
from rfb.models import (
    ChatStreamRequest,
    ProviderSelectRequest,
    ProvidersResponse,
)

router = APIRouter(tags=["chat"])


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/providers", response_model=ProvidersResponse)
async def list_providers(request: Request) -> ProvidersResponse:
    provider_router: ProviderRouter = request.app.state.provider_router
    return await provider_router.get_providers_status()


@router.post("/providers/select", response_model=ProvidersResponse)
async def select_provider(
    payload: ProviderSelectRequest, request: Request
) -> ProvidersResponse:
    provider_router: ProviderRouter = request.app.state.provider_router
    provider_router.select_provider(payload)
    return await provider_router.get_providers_status()


@router.post("/chat/stream")
async def chat_stream(payload: ChatStreamRequest, request: Request) -> StreamingResponse:
    provider_router: ProviderRouter = request.app.state.provider_router
    catalog: LibraryCatalog = request.app.state.catalog
    event_bus: EventBus = request.app.state.event_bus

    system_prompt = build_tutor_system_prompt(response_style=payload.response_style)
    if payload.context_mode != "off" and payload.piece_id:
        record = catalog.get_record(payload.piece_id)
        if record is None:
            raise HTTPException(
                status_code=404, detail=f"Piece not found for context: {payload.piece_id}"
            )
        ctx_text = build_musical_context(
            record,
            mode=payload.context_mode,
            active_view_index=payload.active_view_index,
        )
        if ctx_text:
            system_prompt = (
                f"{system_prompt}\n\n"
                f"ACTIVE PIECE MUSICAL CONTEXT (mode={payload.context_mode}):\n"
                f"{ctx_text}"
            )

    if payload.active_generated_sheet_id and (
        payload.context_mode != "off"
        or any(s.generated_sheet_id == payload.active_generated_sheet_id for s in payload.selections)
    ):
        gen_ctx = build_generated_sheet_context(
            payload.active_generated_sheet_id, request.app.state.config
        )
        if gen_ctx:
            system_prompt = f"{system_prompt}\n\n{gen_ctx}"

    if payload.selections:
        sel_ctx = build_selections_context(
            payload.selections, catalog, request.app.state.config
        )
        if sel_ctx:
            system_prompt = f"{system_prompt}\n\n{sel_ctx}"

    try:
        provider_id, effective_model, token_stream = provider_router.stream_chat(
            messages=payload.messages,
            system_prompt=system_prompt,
            provider_id=payload.provider,
            agent=payload.agent,
            model=payload.model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    async def event_generator() -> AsyncIterator[str]:
        yield _sse_event(
            "meta",
            {
                "provider": provider_id,
                "model": effective_model,
                "context_mode": payload.context_mode,
                "piece_id": payload.piece_id,
                "response_style": payload.response_style,
            },
        )

        merged: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

        async def _pump_tokens() -> None:
            try:
                async for chunk in token_stream:
                    if chunk:
                        await merged.put(("delta", chunk))
                await merged.put(("done", None))
            except Exception as exc:
                await merged.put(("error", str(exc)))

        async def _pump_events() -> None:
            async with event_bus.subscribe() as bus_q:
                while True:
                    item = await bus_q.get()
                    if item.get("event") == "sheet_rendered":
                        await merged.put(("sheet_rendered", item["data"]))

        token_task = asyncio.create_task(_pump_tokens())
        event_task = asyncio.create_task(_pump_events())

        try:
            while True:
                if await request.is_disconnected():
                    break
                kind, value = await merged.get()
                if kind == "delta":
                    yield _sse_event("delta", {"text": value})
                elif kind == "sheet_rendered":
                    yield _sse_event("sheet_rendered", value)
                elif kind == "error":
                    yield _sse_event("error", {"message": value})
                    break
                elif kind == "done":
                    # Flush any sheet_rendered events queued concurrently before exiting.
                    while not merged.empty():
                        rem_kind, rem_val = merged.get_nowait()
                        if rem_kind == "sheet_rendered":
                            yield _sse_event("sheet_rendered", rem_val)
                    yield _sse_event("done", {"ok": True})
                    break
        finally:
            token_task.cancel()
            event_task.cancel()
            with suppress(BaseException):
                await token_task
            with suppress(BaseException):
                await event_task

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
