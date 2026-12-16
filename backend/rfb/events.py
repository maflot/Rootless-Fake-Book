"""In-process async event bus for broadcasting live sheet and catalog updates."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any


class EventBus:
    """Thread-safe fan-out bus for SSE subscribers."""

    def __init__(self) -> None:
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        entry = (loop, queue)
        self._subscribers.append(entry)
        try:
            yield queue
        finally:
            if entry in self._subscribers:
                self._subscribers.remove(entry)

    def publish(self, event: str, data: dict[str, Any]) -> None:
        payload = {"event": event, "data": data}
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        for loop, queue in list(self._subscribers):
            if loop.is_closed():
                continue
            if running_loop is loop:
                queue.put_nowait(payload)
            else:
                loop.call_soon_threadsafe(queue.put_nowait, payload)
