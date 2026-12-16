"""``oauthpy`` provider adapter matching ``github.com/brotherlattice/oauthpy``."""

from __future__ import annotations

import asyncio
import importlib
import inspect
import json
import os
import re
import shutil
import tempfile
from collections.abc import AsyncIterator
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_args

from rfb.config import OauthpyConfig
from rfb.llm.base import format_conversation_prompt, get_isolated_readonly_cwd
from rfb.models import ChatMessage, ModelInfo, ProviderHealth

if TYPE_CHECKING:
    from rfb.mcp_server.tools import RFBMcpService

_RFB_TOOL_BLOCK_RE = re.compile(r"```rfb_tool\s*\n(.*?)\n```", re.DOTALL)

DISALLOWED_PROVIDER_OPTIONS = frozenset(
    {"yolo", "dangerously_skip_permissions", "permission_mode"}
)


def _import_oauthpy() -> Any | None:
    try:
        return importlib.import_module("oauthpy")
    except ImportError:
        return None


def _discover_supported_agents(oauthpy_mod: Any) -> list[str]:
    try:
        client_mod = importlib.import_module("oauthpy.client")
        providers = getattr(client_mod, "_PROVIDERS", None)
        if providers:
            return [str(p) for p in providers]
    except ImportError:
        pass
    provider_name_type = getattr(oauthpy_mod, "ProviderName", None)
    args = get_args(provider_name_type) if provider_name_type is not None else ()
    if args:
        return [str(a) for a in args]
    return ["codex", "claude", "gemini"]


class OauthpyProvider:
    """Drives OAuth-authenticated coding agents via ``oauthpy.Client``."""

    id = "oauthpy"
    label = "oauthpy (Agent Hub)"

    def __init__(
        self,
        config: OauthpyConfig,
        *,
        mcp_service: RFBMcpService | None = None,
    ) -> None:
        self.config = config
        self.mcp_service = mcp_service

    def supported_agents(self) -> list[str]:
        mod = _import_oauthpy()
        if mod is None:
            return ["agy", "claude", "codex", "gemini"]
        return _discover_supported_agents(mod)

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        system_prompt: str,
        model: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        oauthpy_mod = _import_oauthpy()
        if oauthpy_mod is None:
            raise RuntimeError(
                "oauthpy is not installed in this environment. Install with "
                "`pixi install -e oauthpy` or add your local checkout via `pixi add --pypi`."
            )

        agent = (kwargs.get("agent") or self.config.agent or "agy").strip()
        supported = _discover_supported_agents(oauthpy_mod)
        if agent not in supported:
            raise RuntimeError(
                f"oauthpy does not currently expose agent '{agent}' "
                f"(supported: {', '.join(supported)})."
            )

        client_cls = oauthpy_mod.Client
        event_kind = oauthpy_mod.EventKind
        client = client_cls(agent, auth_source=self.config.auth_source or "auto")

        effective_system = system_prompt
        if self.mcp_service is not None:
            effective_system += (
                "\n\nIf direct MCP tools are unavailable in your runtime, you may call an rfb-mcp tool "
                "by outputting a fenced ```rfb_tool JSON block: "
                '{"name": "render_sheet", "arguments": {"title": "...", "lilypond_body": "..."}}.'
            )

        selected_model = (model if model is not None else self.config.model) or None

        opts: dict[str, Any] = {}
        if agent == "claude":
            # Read-only tutor: explicitly disallow file/shell tools.
            opts["allowed_tools"] = []
        raw_opts = kwargs.get("provider_options") or {}
        for k, v in raw_opts.items():
            if k not in DISALLOWED_PROVIDER_OPTIONS:
                opts[k] = v

        running_messages = list(messages)
        max_rounds = 4 if self.mcp_service is not None else 1

        for _ in range(max_rounds):
            prompt = format_conversation_prompt(effective_system, running_messages)
            stream_iter = client.stream(
                prompt,
                cwd=str(get_isolated_readonly_cwd()),
                model=selected_model,
                timeout=self.config.timeout,
                provider_options=opts or None,
            )

            turn_parts: list[str] = []
            async for event in stream_iter:
                kind = getattr(event, "kind", None)
                text = getattr(event, "text", None)
                raw = getattr(event, "raw", None)

                if kind == getattr(event_kind, "ERROR", "error"):
                    raise RuntimeError(text or f"oauthpy ({agent}) emitted an error event")
                if kind == getattr(event_kind, "MESSAGE", "message") and text:
                    if type(raw).__name__ == "SystemMessage":
                        continue
                    turn_parts.append(text)
                    yield text

            if self.mcp_service is None:
                break

            full_turn = "".join(turn_parts)
            match = _RFB_TOOL_BLOCK_RE.search(full_turn)
            if not match:
                break

            try:
                call_obj = json.loads(match.group(1))
            except json.JSONDecodeError:
                break

            tool_result = await asyncio.to_thread(
                self.mcp_service.dispatch_tool,
                str(call_obj.get("name", "")),
                call_obj.get("arguments") or {},
            )
            running_messages.append(ChatMessage(role="assistant", content=full_turn))
            running_messages.append(
                ChatMessage(
                    role="user",
                    content=(
                        "TOOL RESULT from rfb-mcp:\n"
                        + json.dumps(tool_result, ensure_ascii=False)
                        + "\nContinue answering the pianist (or fix errors and retry if ok=false)."
                    ),
                )
            )

    async def health_check(self) -> ProviderHealth:
        oauthpy_mod = _import_oauthpy()
        if oauthpy_mod is None:
            return ProviderHealth(
                available=False,
                status="not_installed",
                detail=(
                    "oauthpy package is not installed. Run `pixi install -e oauthpy` or attach "
                    "a local editable checkout in pyproject.toml."
                ),
            )

        version = getattr(oauthpy_mod, "__version__", "installed")
        supported = _discover_supported_agents(oauthpy_mod)
        agent = (self.config.agent or "agy").strip()
        if agent not in supported:
            return ProviderHealth(
                available=False,
                status="agent_unsupported",
                detail=(
                    f"oauthpy {version} supports [{', '.join(supported)}]; selected agent "
                    f"'{agent}' is not yet exposed by this build."
                ),
            )

        try:
            client_cls = oauthpy_mod.Client
            client = client_cls(agent, auth_source=self.config.auth_source or "auto")
            status_res = client.auth_status()
            if inspect.isawaitable(status_res):
                status_res = await status_res
            installed = bool(getattr(status_res, "installed", False))
            authenticated = bool(getattr(status_res, "authenticated", False))
            mode = getattr(status_res, "mode", "unknown")
            if installed and authenticated:
                return ProviderHealth(
                    available=True,
                    status="ready",
                    detail=f"oauthpy {version} · agent={agent} · auth={mode}",
                )
            if not installed:
                return ProviderHealth(
                    available=False,
                    status="not_installed",
                    detail=f"oauthpy {version} found, but '{agent}' CLI/SDK is not installed.",
                )
            return ProviderHealth(
                available=False,
                status="auth_required",
                detail=f"oauthpy {version}: '{agent}' is installed but not authenticated.",
            )
        except Exception as exc:
            return ProviderHealth(
                available=False,
                status="error",
                detail=f"oauthpy health check failed for agent '{agent}': {exc}",
            )

    async def list_models(self) -> list[ModelInfo]:
        agent = (self.config.agent or "agy").strip()
        mod = _import_oauthpy()
        if mod is not None:
            try:
                defaults_mod = importlib.import_module("oauthpy.defaults")
                if agent == "claude":
                    aliases = getattr(defaults_mod, "CLAUDE_MODEL_ALIASES", ())
                    return [ModelInfo(id=str(m), label=f"Claude: {m}") for m in aliases]
                if agent == "codex":
                    examples = getattr(defaults_mod, "CODEX_MODEL_EXAMPLES", ())
                    return [ModelInfo(id=str(m), label=f"Codex: {m}") for m in examples]
                if agent == "gemini":
                    examples = getattr(defaults_mod, "GEMINI_MODEL_EXAMPLES", ())
                    return [ModelInfo(id=str(m), label=f"Gemini: {m}") for m in examples]
            except ImportError:
                pass
        return [
            ModelInfo(id="", label=f"Default ({agent})"),
        ]

    async def transcribe_image(
        self,
        image_path: Path,
        mime_type: str,
        prompt: str,
        *,
        model: str | None = None,
    ) -> str:
        """Stage read-only image for ``oauthpy.Client`` vision transcription."""
        _ = mime_type
        oauthpy_mod = _import_oauthpy()
        if oauthpy_mod is None:
            raise RuntimeError(
                "oauthpy is not installed. Install with `pixi install -e oauthpy` or select `agy` in Settings."
            )

        agent = (self.config.agent or "agy").strip()
        supported = _discover_supported_agents(oauthpy_mod)
        if agent not in supported:
            raise RuntimeError(
                f"oauthpy does not expose agent '{agent}' (supported: {', '.join(supported)})."
            )

        client_cls = oauthpy_mod.Client
        event_kind = oauthpy_mod.EventKind
        client = client_cls(agent, auth_source=self.config.auth_source or "auto")
        selected_model = (model if model is not None else self.config.model) or None

        ext = image_path.suffix.lower() or ".png"
        with tempfile.TemporaryDirectory(prefix="rfb-oauthpy-import-") as tmp:
            stage_dir = Path(tmp)
            staged = stage_dir / f"lead_sheet{ext}"
            shutil.copy2(image_path, staged)
            with suppress(OSError):
                os.chmod(staged, 0o400)
                os.chmod(stage_dir, 0o500)
            try:
                stream_iter = client.stream(
                    prompt,
                    cwd=str(stage_dir),
                    model=selected_model,
                    timeout=self.config.timeout,
                )
                parts: list[str] = []
                async for event in stream_iter:
                    kind = getattr(event, "kind", None)
                    text = getattr(event, "text", None)
                    raw = getattr(event, "raw", None)
                    if kind == getattr(event_kind, "ERROR", "error"):
                        raise RuntimeError(text or f"oauthpy ({agent}) vision error")
                    if kind == getattr(event_kind, "MESSAGE", "message") and text:
                        if type(raw).__name__ == "SystemMessage":
                            continue
                        parts.append(text)
                return "".join(parts)
            finally:
                with suppress(OSError):
                    os.chmod(stage_dir, 0o700)
                    os.chmod(staged, 0o600)
