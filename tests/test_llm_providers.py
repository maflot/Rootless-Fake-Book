"""Tests for agy, oauthpy, openai_compat providers and ProviderRouter."""

from __future__ import annotations

import builtins
import json
import logging
import subprocess
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pytest

from rfb.config import AgyConfig, OauthpyConfig, OpenAICompatConfig, RFBConfig
from rfb.llm.agy_provider import AgyProvider
from rfb.llm.base import get_isolated_readonly_cwd
from rfb.llm.oauthpy_provider import OauthpyProvider
from rfb.llm.openai_compat_provider import OpenAICompatProvider
from rfb.llm.router import ProviderRouter
from rfb.models import ChatMessage, ProviderSelectRequest


class _FakeStdout:
    def __init__(self, lines: list[bytes]) -> None:
        self._lines = list(lines)

    async def readline(self) -> bytes:
        if not self._lines:
            return b""
        return self._lines.pop(0)


class _FakeStderr:
    def __init__(self, data: bytes = b"") -> None:
        self._data = data

    async def read(self) -> bytes:
        return self._data


class _FakeProcess:
    def __init__(self, lines: list[bytes], returncode: int = 0) -> None:
        self.stdout = _FakeStdout(lines)
        self.stderr = _FakeStderr()
        self.returncode: int | None = None
        self._final_rc = returncode

    async def wait(self) -> int:
        self.returncode = self._final_rc
        return self._final_rc

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


@pytest.mark.asyncio
async def test_agy_provider_stream_and_security_guardrail(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    ndjson_lines = [
        json.dumps({"event": "init", "conversation_id": "abc"}).encode() + b"\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {"step_type": "agent_response", "text_delta": "E-G-"},
            }
        ).encode()
        + b"\n",
        json.dumps(
            {
                "event": "step_update",
                "step_update": {"step_type": "agent_response", "text_delta": "B-D"},
            }
        ).encode()
        + b"\n",
        json.dumps(
            {"event": "result", "result": {"status": "SUCCESS", "response": "E-G-B-D"}}
        ).encode()
        + b"\n",
    ]

    async def fake_exec(*cmd: str, **kwargs: Any) -> _FakeProcess:
        captured["cmd"] = list(cmd)
        captured["cwd"] = kwargs.get("cwd")
        return _FakeProcess(ndjson_lines)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    provider = AgyProvider(AgyConfig(binary="/usr/local/bin/agy"))
    # Default config omits both --model and --effort
    default_cmd = provider.build_command("ping")
    assert "--model" not in default_cmd
    assert "--effort" not in default_cmd

    explicit_cmd = provider.build_command("ping", model="gemini-4-hydrogen-low", effort="low")
    assert "--model" in explicit_cmd and "gemini-4-hydrogen-low" in explicit_cmd
    assert "--effort" in explicit_cmd and "low" in explicit_cmd

    chunks: list[str] = []
    async for chunk in provider.stream_chat(
        [ChatMessage(role="user", content="Spell Cmaj9 rootless Type A")],
        system_prompt="Jazz tutor",
    ):
        chunks.append(chunk)

    assert "".join(chunks) == "E-G-B-D"
    assert "--model" not in captured["cmd"]
    assert "--effort" not in captured["cmd"]
    assert "--dangerously-skip-permissions" not in captured["cmd"]
    assert "--yolo" not in captured["cmd"]
    assert "--output-format" in captured["cmd"]
    assert "stream-json" in captured["cmd"]
    settings_args = [a for a in captured["cmd"] if a.startswith("--settings=")]
    assert len(settings_args) == 1
    settings_obj = json.loads(settings_args[0].split("=", 1)[1])
    assert "mcp(rfb-mcp/render_sheet)" in settings_obj["permissions"]["allow"]
    assert "command(*)" in settings_obj["permissions"]["deny"]
    assert captured["cwd"] == str(get_isolated_readonly_cwd())
    assert (get_isolated_readonly_cwd() / ".agents" / "mcp_config.json").is_file()


@pytest.mark.asyncio
async def test_agy_provider_list_models_tsv_and_stale_fallback(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fake_run(cmd: list[str], **kwargs: Any) -> Any:
        assert cmd[1] == "models"
        return types.SimpleNamespace(
            returncode=0,
            stdout=(
                "gemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n"
                "claude-sonnet-5-5-medium\tClaude Sonnet 5.5 (Medium)\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    cmds: list[list[str]] = []
    ok_lines = [
        json.dumps(
            {"event": "result", "result": {"status": "SUCCESS", "response": "Fallback OK"}}
        ).encode()
        + b"\n"
    ]

    async def fake_exec(*cmd: str, **kwargs: Any) -> _FakeProcess:
        cmds.append(list(cmd))
        return _FakeProcess(ok_lines)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    provider = AgyProvider(AgyConfig(binary="/usr/local/bin/agy", model="stale-removed-model"))
    models = await provider.list_models()
    assert models[0].id == ""
    assert {m.id for m in models} >= {"", "gemini-4-hydrogen-low", "claude-sonnet-5-5-medium"}

    with caplog.at_level(logging.WARNING):
        out: list[str] = []
        async for ch in provider.stream_chat(
            [ChatMessage(role="user", content="Hello")],
            system_prompt="Tutor",
        ):
            out.append(ch)
    assert "".join(out) == "Fallback OK"
    assert "--model" not in cmds[0]
    assert provider.config.model == ""
    assert "stale-removed-model" in caplog.text

    # Runtime retry if agy itself rejects a cached/override model string
    calls: list[list[str]] = []

    async def fake_exec_retry(*cmd: str, **kwargs: Any) -> _FakeProcess:
        calls.append(list(cmd))
        if "--model" in cmd:
            err_lines = [
                json.dumps(
                    {
                        "event": "error",
                        "message": "invalid model selection: unknown model",
                    }
                ).encode()
                + b"\n"
            ]
            return _FakeProcess(err_lines)
        return _FakeProcess(ok_lines)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec_retry)
    provider._live_models_fetched = False
    provider._models_cache = None
    retried: list[str] = []
    with caplog.at_level(logging.WARNING):
        async for ch in provider.stream_chat(
            [ChatMessage(role="user", content="Hi")],
            system_prompt="Tutor",
            model="gemini-4-hydrogen-low",
        ):
            retried.append(ch)
    assert "".join(retried) == "Fallback OK"
    assert len(calls) == 2
    assert "--model" in calls[0] and "--model" not in calls[1]


@pytest.mark.asyncio
async def test_oauthpy_provider_missing_and_unsupported_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import = builtins.__import__

    def fail_oauthpy(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "oauthpy" or name.startswith("oauthpy."):
            raise ImportError("No module named 'oauthpy'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fail_oauthpy)
    prov = OauthpyProvider(OauthpyConfig(agent="agy"))
    health = await prov.health_check()
    assert health.available is False
    assert health.status == "not_installed"

    # Now inject a mock oauthpy without 'agy' in ProviderName
    monkeypatch.setattr(builtins, "__import__", real_import)
    fake_oauthpy = types.ModuleType("oauthpy")
    fake_oauthpy.__version__ = "0.1.0"
    fake_oauthpy.ProviderName = Literal["codex", "claude", "gemini"]

    class _FakeKind:
        MESSAGE = "message"
        ERROR = "error"

    fake_oauthpy.EventKind = _FakeKind

    @dataclass
    class _FakeAuth:
        installed: bool = True
        authenticated: bool = True
        mode: str = "oauth"

    @dataclass
    class _FakeEvent:
        kind: str
        text: str | None = None
        raw: Any = None

    recorded_stream: dict[str, Any] = {}

    class _FakeClient:
        def __init__(self, provider: str, *, auth_source: str = "auto") -> None:
            self.provider = provider
            self.auth_source = auth_source

        async def auth_status(self) -> _FakeAuth:
            return _FakeAuth()

        async def stream(self, prompt: str, **kwargs: Any) -> Any:
            recorded_stream["prompt"] = prompt
            recorded_stream.update(kwargs)

            class SystemMessage:
                pass

            yield _FakeEvent(kind="message", text="sys", raw=SystemMessage())
            yield _FakeEvent(kind="message", text="Rootless ")
            yield _FakeEvent(kind="message", text="voicing")

    fake_oauthpy.Client = _FakeClient
    fake_client_sub = types.ModuleType("oauthpy.client")
    fake_client_sub._PROVIDERS = ("codex", "claude", "gemini")

    monkeypatch.setitem(sys.modules, "oauthpy", fake_oauthpy)
    monkeypatch.setitem(sys.modules, "oauthpy.client", fake_client_sub)

    health_agy = await OauthpyProvider(OauthpyConfig(agent="agy")).health_check()
    assert health_agy.available is False
    assert health_agy.status == "agent_unsupported"

    claude_prov = OauthpyProvider(OauthpyConfig(agent="claude"))
    health_claude = await claude_prov.health_check()
    assert health_claude.available is True
    assert health_claude.status == "ready"

    out: list[str] = []
    async for ch in claude_prov.stream_chat(
        [ChatMessage(role="user", content="Explain Type B")],
        system_prompt="Tutor",
        provider_options={"dangerously_skip_permissions": True, "max_retries": 1},
    ):
        out.append(ch)
    assert "".join(out) == "Rootless voicing"
    assert recorded_stream["cwd"] == str(get_isolated_readonly_cwd())
    assert "dangerously_skip_permissions" not in recorded_stream["provider_options"]
    assert recorded_stream["provider_options"]["allowed_tools"] == []


@pytest.mark.asyncio
async def test_openai_compat_sse_streaming(monkeypatch: pytest.MonkeyPatch) -> None:
    sse_lines = [
        'data: {"choices":[{"delta":{"content":"Play "}}]}',
        'data: {"choices":[{"delta":{"content":"F-A-C-E"}}]}',
        "data: [DONE]",
    ]

    class _FakeStreamResp:
        status_code = 200

        async def __aenter__(self) -> _FakeStreamResp:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def aiter_lines(self) -> Any:
            for line in sse_lines:
                yield line

    class _FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> _FakeAsyncClient:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        def stream(self, method: str, url: str, **kwargs: Any) -> _FakeStreamResp:
            assert method == "POST"
            assert url == "http://localhost:1234/v1/chat/completions"
            return _FakeStreamResp()

    monkeypatch.setattr("httpx.AsyncClient", _FakeAsyncClient)

    prov = OpenAICompatProvider(
        OpenAICompatConfig(base_url="http://localhost:1234", model="qwen-piano")
    )
    chunks: list[str] = []
    async for ch in prov.stream_chat(
        [ChatMessage(role="user", content="Dm9 Type A?")],
        system_prompt="Tutor",
    ):
        chunks.append(ch)
    assert "".join(chunks) == "Play F-A-C-E"


@pytest.mark.asyncio
async def test_openai_compat_tool_loop_self_heals_lilypond_errors(
    monkeypatch: pytest.MonkeyPatch, isolated_config: RFBConfig, tmp_path: Path
) -> None:
    from rfb.library.catalog import LibraryCatalog
    from rfb.mcp_server.tools import RFBMcpService

    cfg = isolated_config.model_copy(deep=True)
    cfg.rfb_root = tmp_path
    service = RFBMcpService(cfg, LibraryCatalog(cfg))

    rounds: list[list[dict[str, Any]]] = []

    round1 = [
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"tc1","function":{"name":"render_sheet","arguments":"{\\"title\\":\\"Bad\\",\\"lilypond_body\\":\\"\\\\broken\\"}"}}]}}]}',
        "data: [DONE]",
    ]
    good_body = json.dumps({"title": "Fixed", "lilypond_body": "\\score { \\new Staff { c'1 } }"})
    round2 = [
        f'data: {{"choices":[{{"delta":{{"tool_calls":[{{"index":0,"id":"tc2","function":{{"name":"render_sheet","arguments":{json.dumps(good_body)}}}}}]}}}}]}}',
        "data: [DONE]",
    ]
    round3 = [
        'data: {"choices":[{"delta":{"content":"Rendered your sheet."}}]}',
        "data: [DONE]",
    ]
    scripted = [round1, round2, round3]

    class _FakeStreamResp:
        status_code = 200

        def __init__(self, lines: list[str]) -> None:
            self._lines = lines

        async def __aenter__(self) -> _FakeStreamResp:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def aiter_lines(self) -> Any:
            for line in self._lines:
                yield line

    class _FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> _FakeAsyncClient:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        def stream(self, method: str, url: str, **kwargs: Any) -> _FakeStreamResp:
            rounds.append(kwargs["json"]["messages"])
            return _FakeStreamResp(scripted.pop(0))

    monkeypatch.setattr("httpx.AsyncClient", _FakeAsyncClient)

    prov = OpenAICompatProvider(
        OpenAICompatConfig(base_url="http://localhost:1234", model="qwen-piano"),
        mcp_service=service,
    )
    chunks: list[str] = []
    async for ch in prov.stream_chat(
        [ChatMessage(role="user", content="Generate a C major note")],
        system_prompt="Tutor",
    ):
        chunks.append(ch)

    assert "".join(chunks) == "Rendered your sheet."
    assert len(rounds) == 3
    first_tool_res = json.loads(rounds[1][-1]["content"])
    second_tool_res = json.loads(rounds[2][-1]["content"])
    assert first_tool_res["ok"] is False
    assert second_tool_res["ok"] is True


def test_provider_router_switching(isolated_config: RFBConfig) -> None:
    router = ProviderRouter(isolated_config)
    assert router.get_provider().id == "agy"

    router.select_provider(
        ProviderSelectRequest(
            provider="openai_compat",
            base_url="http://localhost:11434/v1",
            model="llama3.2",
            persist=False,
        )
    )
    assert router.get_provider().id == "openai_compat"
    assert router.effective_model("openai_compat") == "llama3.2"
