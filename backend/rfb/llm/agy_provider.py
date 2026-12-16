"""Standalone ``agy`` CLI tutor provider (read-only baseline)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncIterator
from contextlib import suppress
from pathlib import Path
from typing import Any

from rfb.config import AgyConfig, find_rfb_root
from rfb.llm.base import format_conversation_prompt, get_isolated_readonly_cwd
from rfb.models import ChatMessage, ModelInfo, ProviderHealth

logger = logging.getLogger(__name__)

FORBIDDEN_AGY_FLAGS = frozenset({"--dangerously-skip-permissions", "--yolo"})

FALLBACK_AGY_MODELS = [
    ModelInfo(id="", label="Auto (agy default)"),
    ModelInfo(id="gemini-4-hydrogen-low", label="Gemini 4 Hydrogen (Low)"),
    ModelInfo(id="gemini-4-hydrogen-medium", label="Gemini 4 Hydrogen (Medium)"),
    ModelInfo(id="gemini-4-hydrogen-high", label="Gemini 4 Hydrogen (High)"),
    ModelInfo(id="claude-sonnet-5-5-medium", label="Claude Sonnet 5.5 (Medium)"),
    ModelInfo(id="claude-opus-5-5-medium", label="Claude Opus 5.5 (Medium)"),
]


def _is_invalid_model_error(message: str) -> bool:
    low = message.lower()
    return (
        "invalid model selection" in low
        or "not recognized as a known model" in low
        or "unknown model" in low
    )


class AgyProvider:
    """Stream AI music tutor responses via the local ``agy`` CLI."""

    id = "agy"
    label = "agy CLI (Local Baseline)"

    def __init__(
        self,
        config: AgyConfig,
        *,
        rfb_root: Path | None = None,
        server_port: int = 8420,
    ) -> None:
        self.config = config
        self.rfb_root = (rfb_root or find_rfb_root()).resolve()
        self.server_port = server_port
        self._models_cache: tuple[float, list[ModelInfo]] | None = None
        self._live_models_fetched: bool = False

    def prepare_mcp_sandbox(self) -> Path:
        """Ensure isolated temp dir contains a read-only ``.agents/mcp_config.json`` for ``rfb-mcp``."""
        sandbox_dir = get_isolated_readonly_cwd()
        agents_dir = sandbox_dir / ".agents"
        cfg_path = agents_dir / "mcp_config.json"

        payload = {
            "mcpServers": {
                "rfb-mcp": {
                    "command": sys.executable,
                    "args": ["-m", "rfb.mcp_server"],
                    "env": {
                        "RFB_ROOT": str(self.rfb_root),
                        "RFB_API_URL": f"http://127.0.0.1:{self.server_port}",
                    },
                    "tools": {
                        "list_pieces": {"eager": True},
                        "get_piece_source": {"eager": True},
                        "render_sheet": {"eager": True},
                        "patch_sheet": {"eager": True},
                    },
                }
            }
        }
        desired = json.dumps(payload, indent=2)
        current = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else ""
        if current != desired:
            with suppress(OSError):
                os.chmod(sandbox_dir, 0o700)
                if agents_dir.exists():
                    os.chmod(agents_dir, 0o700)
            agents_dir.mkdir(parents=True, exist_ok=True)
            if cfg_path.exists():
                with suppress(OSError):
                    os.chmod(cfg_path, 0o600)
            cfg_path.write_text(desired, encoding="utf-8")
            with suppress(OSError):
                os.chmod(cfg_path, 0o400)
                os.chmod(agents_dir, 0o500)
                os.chmod(sandbox_dir, 0o500)
        return sandbox_dir

    def _mcp_settings_json(self) -> str:
        return json.dumps(
            {
                "permissions": {
                    "allow": [
                        "mcp(rfb-mcp/list_pieces)",
                        "mcp(rfb-mcp/get_piece_source)",
                        "mcp(rfb-mcp/render_sheet)",
                        "mcp(rfb-mcp/patch_sheet)",
                    ],
                    "deny": [
                        "command(*)",
                        "write_file(*)",
                        "edit_file(*)",
                    ],
                }
            },
            separators=(",", ":"),
        )

    def resolve_binary(self) -> str | None:
        if self.config.binary:
            return self.config.binary
        found = shutil.which("agy")
        if found:
            return found
        local_bin = Path.home() / ".local" / "bin" / "agy"
        if local_bin.is_file():
            return str(local_bin)
        return None

    def _vision_settings_json(self) -> str:
        return json.dumps(
            {
                "permissions": {
                    "allow": ["view_file(*)", "read_file(*)"],
                    "deny": ["command(*)", "write_file(*)", "edit_file(*)"],
                }
            },
            separators=(",", ":"),
        )

    def build_command(
        self,
        prompt: str,
        model: str | None = None,
        effort: str | None = None,
        *,
        settings_json: str | None = None,
    ) -> list[str]:
        binary = self.resolve_binary()
        if not binary:
            raise RuntimeError("`agy` binary not found on PATH or ~/.local/bin/agy.")

        selected_model = (model if model is not None else self.config.model or "").strip()
        selected_effort = (effort if effort is not None else self.config.effort or "").strip()
        cmd = [
            binary,
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
            f"--settings={settings_json or self._mcp_settings_json()}",
        ]
        if selected_model:
            cmd.extend(["--model", selected_model])
        if selected_effort:
            cmd.extend(["--effort", selected_effort])
        cmd.append(f"--print={prompt}")

        # Defense-in-depth: never allow permission-bypass flags in argv.
        for arg in cmd:
            if arg in FORBIDDEN_AGY_FLAGS:
                raise RuntimeError(f"Refusing forbidden permission flag: {arg}")
        return cmd

    async def _run_once(
        self,
        prompt: str,
        *,
        model: str,
        effort: str,
        cwd: str,
        settings_json: str | None = None,
    ) -> AsyncIterator[str]:
        cmd = self.build_command(
            prompt, model=model, effort=effort, settings_json=settings_json
        )
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=1024 * 1024,
        )

        saw_delta = False
        stderr_bytes = b""
        try:
            assert proc.stdout is not None
            while True:
                raw_line = await asyncio.wait_for(
                    proc.stdout.readline(), timeout=self.config.timeout
                )
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue

                ev_type = payload.get("event")
                if ev_type == "step_update":
                    su = payload.get("step_update") or {}
                    if su.get("step_type") == "agent_response":
                        delta = su.get("text_delta")
                        if isinstance(delta, str) and delta:
                            saw_delta = True
                            yield delta
                elif ev_type == "result":
                    res = payload.get("result") or {}
                    if res.get("status") not in (None, "SUCCESS"):
                        err_msg = res.get("error") or res.get("response") or "agy returned error"
                        raise RuntimeError(str(err_msg))
                    if not saw_delta:
                        full_text = res.get("response")
                        if isinstance(full_text, str) and full_text:
                            saw_delta = True
                            yield full_text
                elif ev_type == "error":
                    err = payload.get("error") or payload.get("message") or "agy stream error"
                    raise RuntimeError(str(err))

            if proc.stderr is not None:
                stderr_bytes = await proc.stderr.read()
            rc = await proc.wait()
            if rc != 0 and not saw_delta:
                err_txt = stderr_bytes.decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"agy exited with status {rc}: {err_txt}")
        finally:
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.terminate()
                with suppress(Exception):
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                if proc.returncode is None:
                    with suppress(ProcessLookupError):
                        proc.kill()

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        system_prompt: str,
        model: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        prompt = format_conversation_prompt(system_prompt, messages)
        selected_model = (model if model is not None else self.config.model or "").strip()
        effort_kw = kwargs.get("effort")
        selected_effort = (
            str(effort_kw) if effort_kw is not None else (self.config.effort or "")
        ).strip()

        if selected_model:
            known = await self.list_models()
            if self._live_models_fetched and selected_model not in {m.id for m in known}:
                logger.warning(
                    "Unknown agy model %r; falling back to agy active default.",
                    selected_model,
                )
                if self.config.model == selected_model:
                    self.config.model = ""
                selected_model = ""
                selected_effort = ""

        cwd = str(self.prepare_mcp_sandbox())
        yielded = False
        try:
            async for chunk in self._run_once(
                prompt,
                model=selected_model,
                effort=selected_effort,
                cwd=cwd,
            ):
                yielded = True
                yield chunk
        except RuntimeError as exc:
            if (
                not yielded
                and (selected_model or selected_effort)
                and _is_invalid_model_error(str(exc))
            ):
                logger.warning(
                    "agy rejected model=%r effort=%r (%s); retrying with agy default.",
                    selected_model,
                    selected_effort,
                    exc,
                )
                self._models_cache = None
                self._live_models_fetched = False
                if self.config.model == selected_model:
                    self.config.model = ""
                if self.config.effort == selected_effort:
                    self.config.effort = ""
                async for chunk in self._run_once(prompt, model="", effort="", cwd=cwd):
                    yield chunk
            else:
                raise

    async def transcribe_image(
        self,
        image_path: Path,
        mime_type: str,
        prompt: str,
        *,
        model: str | None = None,
    ) -> str:
        """Stage image read-only in a temp sandbox dir and run ``agy`` vision transcription."""
        _ = mime_type
        selected_model = (model if model is not None else self.config.model or "").strip()
        if selected_model:
            known = await self.list_models()
            if self._live_models_fetched and selected_model not in {m.id for m in known}:
                logger.warning(
                    "Unknown agy model %r; falling back to agy active default.",
                    selected_model,
                )
                selected_model = ""

        ext = image_path.suffix.lower() or ".png"
        with tempfile.TemporaryDirectory(prefix="rfb-import-sandbox-") as tmp:
            stage_dir = Path(tmp)
            staged = stage_dir / f"lead_sheet{ext}"
            shutil.copy2(image_path, staged)
            with suppress(OSError):
                os.chmod(staged, 0o400)
                os.chmod(stage_dir, 0o500)

            try:
                chunks: list[str] = []
                try:
                    async for ch in self._run_once(
                        prompt,
                        model=selected_model,
                        effort="",
                        cwd=str(stage_dir),
                        settings_json=self._vision_settings_json(),
                    ):
                        chunks.append(ch)
                    return "".join(chunks)
                except RuntimeError as exc:
                    if selected_model and _is_invalid_model_error(str(exc)):
                        logger.warning(
                            "agy rejected model=%r during image import (%s); retrying with default.",
                            selected_model,
                            exc,
                        )
                        chunks.clear()
                        async for ch in self._run_once(
                            prompt,
                            model="",
                            effort="",
                            cwd=str(stage_dir),
                            settings_json=self._vision_settings_json(),
                        ):
                            chunks.append(ch)
                        return "".join(chunks)
                    raise
            finally:
                with suppress(OSError):
                    os.chmod(stage_dir, 0o700)
                    os.chmod(staged, 0o600)

    async def health_check(self) -> ProviderHealth:
        binary = self.resolve_binary()
        if not binary:
            return ProviderHealth(
                available=False,
                status="not_installed",
                detail="agy CLI binary not found on PATH or ~/.local/bin/agy.",
            )

        def _probe() -> tuple[int, str, str]:
            proc = subprocess.run(
                [binary, "--version"],
                cwd=str(get_isolated_readonly_cwd()),
                capture_output=True,
                text=True,
                timeout=8,
            )
            return proc.returncode, proc.stdout.strip(), proc.stderr.strip()

        try:
            rc, out, err = await asyncio.to_thread(_probe)
        except Exception as exc:
            return ProviderHealth(
                available=False,
                status="error",
                detail=f"Failed to invoke agy: {exc}",
            )

        if rc != 0:
            return ProviderHealth(
                available=False,
                status="error",
                detail=err or f"agy --version exited with code {rc}",
            )
        return ProviderHealth(
            available=True,
            status="ready",
            detail=f"agy {out or 'installed'} ({binary})",
        )

    async def list_models(self) -> list[ModelInfo]:
        now = time.monotonic()
        if self._models_cache and (now - self._models_cache[0]) < 60.0:
            return self._models_cache[1]

        binary = self.resolve_binary()
        if not binary:
            return FALLBACK_AGY_MODELS

        def _fetch() -> list[ModelInfo]:
            proc = subprocess.run(
                [binary, "models"],
                cwd=str(get_isolated_readonly_cwd()),
                capture_output=True,
                text=True,
                timeout=12,
            )
            if proc.returncode != 0:
                return []
            models: list[ModelInfo] = []
            seen: set[str] = set()
            for raw_line in proc.stdout.splitlines():
                # Strip spinner updates separated by \r and ANSI escapes.
                seg = raw_line.split("\r")[-1]
                seg = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", seg).strip()
                m = re.match(r"^([a-z0-9][a-z0-9._-]{2,})(?:\t+|\s{2,})(.+)$", seg)
                if m:
                    mid = m.group(1).strip()
                    label = m.group(2).strip()
                    if mid not in seen:
                        seen.add(mid)
                        models.append(ModelInfo(id=mid, label=label))
            return models

        try:
            parsed = await asyncio.to_thread(_fetch)
        except Exception:
            parsed = []

        if parsed:
            self._live_models_fetched = True
            result = [ModelInfo(id="", label="Auto (agy default)"), *parsed]
        else:
            self._live_models_fetched = False
            result = list(FALLBACK_AGY_MODELS)
        self._models_cache = (now, result)
        return result
