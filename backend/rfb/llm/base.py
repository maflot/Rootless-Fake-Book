"""LLM tutor provider abstractions and safety helpers."""

from __future__ import annotations

import os
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from rfb.models import ChatMessage, ModelInfo, ProviderHealth


@runtime_checkable
class TutorProvider(Protocol):
    """Abstract interface implemented by every AI music tutor backend."""

    id: str
    label: str

    def stream_chat(
        self,
        messages: list[ChatMessage],
        system_prompt: str,
        model: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Yield streamed response text chunks for a chat conversation."""
        ...

    async def health_check(self) -> ProviderHealth:
        """Return availability and diagnostic status."""
        ...

    async def list_models(self) -> list[ModelInfo]:
        """Return selectable models for this provider."""
        ...


def get_isolated_readonly_cwd() -> Path:
    """Return an empty read-only temporary directory for agent subprocesses.

    Running CLI agents inside an empty read-only directory guarantees they
    cannot inspect or modify workspace files even if misconfigured.
    """
    sandbox_dir = Path(tempfile.gettempdir()) / "rfb-tutor-sandbox"
    if not sandbox_dir.exists():
        sandbox_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(sandbox_dir, 0o500)
    except OSError:
        pass
    return sandbox_dir


def format_conversation_prompt(system_prompt: str, messages: list[ChatMessage]) -> str:
    """Format system instructions and multi-turn chat history into one prompt."""
    parts = [f"SYSTEM INSTRUCTIONS:\n{system_prompt.strip()}"]
    if len(messages) > 1:
        history_lines = ["CONVERSATION SO FAR:"]
        for msg in messages[:-1]:
            speaker = "Pianist" if msg.role == "user" else "Tutor"
            history_lines.append(f"{speaker}: {msg.content.strip()}")
        parts.append("\n".join(history_lines))

    latest = messages[-1]
    parts.append(f"PIANIST QUESTION:\n{latest.content.strip()}")
    return "\n\n---\n\n".join(parts)
