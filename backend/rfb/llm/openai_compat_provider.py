"""Generic OpenAI-compatible ``/v1/chat/completions`` SSE tutor provider with MCP tool loop."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from rfb.config import OpenAICompatConfig
from rfb.mcp_server.tools import OPENAI_TOOL_SCHEMAS
from rfb.models import ChatMessage, ModelInfo, ProviderHealth

if TYPE_CHECKING:
    from rfb.mcp_server.tools import RFBMcpService


def _normalize_base_url(raw: str) -> str:
    base = (raw or "").strip().rstrip("/")
    if not base:
        return ""
    if not base.endswith("/v1") and "/v1/" not in base:
        # Respect explicit /v1beta/openai or similar versioned paths; append /v1 otherwise.
        if not any(seg in base for seg in ("/openai", "/api/")):
            return f"{base}/v1"
    return base


class OpenAICompatProvider:
    """Async httpx SSE client for LM Studio, Ollama, vLLM, OpenRouter, or OpenAI."""

    id = "openai_compat"
    label = "OpenAI-Compatible (/v1)"

    def __init__(
        self,
        config: OpenAICompatConfig,
        *,
        mcp_service: RFBMcpService | None = None,
    ) -> None:
        self.config = config
        self.mcp_service = mcp_service

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        system_prompt: str,
        model: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        base_url = _normalize_base_url(self.config.base_url)
        if not base_url:
            raise RuntimeError("OpenAI-compatible base_url is not configured.")

        selected_model = (model if model is not None else self.config.model) or ""
        if not selected_model:
            models = await self.list_models()
            if models:
                selected_model = models[0].id
        if not selected_model:
            raise RuntimeError(
                "No model configured or discovered on the OpenAI-compatible endpoint."
            )

        payload_messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt}
        ] + [{"role": m.role, "content": m.content} for m in messages]

        url = f"{base_url}/chat/completions"
        use_tools = self.mcp_service is not None
        max_rounds = 4 if use_tools else 1

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            for round_idx in range(max_rounds):
                payload: dict[str, Any] = {
                    "model": selected_model,
                    "messages": list(payload_messages),
                    "stream": True,
                    "temperature": 0.4,
                }
                if use_tools:
                    payload["tools"] = OPENAI_TOOL_SCHEMAS

                assistant_text_parts: list[str] = []
                tool_calls_by_idx: dict[int, dict[str, str]] = {}

                async with client.stream(
                    "POST", url, headers=self._headers(), json=payload
                ) as response:
                    if response.status_code == 400 and use_tools and round_idx == 0:
                        # Some OpenAI-compatible servers reject the `tools` parameter; retry plain.
                        await response.aread()
                        use_tools = False
                        continue
                    if response.status_code >= 400:
                        body = await response.aread()
                        raise RuntimeError(
                            f"OpenAI-compatible endpoint returned {response.status_code}: "
                            f"{body.decode('utf-8', errors='replace')[:400]}"
                        )

                    async for raw_line in response.aiter_lines():
                        line = raw_line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        choice = choices[0]
                        delta = choice.get("delta") or {}

                        content = delta.get("content")
                        if content is None:
                            content = (choice.get("message") or {}).get("content")
                        if isinstance(content, str) and content:
                            assistant_text_parts.append(content)
                            yield content

                        for tc in delta.get("tool_calls") or []:
                            idx = int(tc.get("index", 0))
                            entry = tool_calls_by_idx.setdefault(
                                idx, {"id": f"call_{idx}", "name": "", "arguments": ""}
                            )
                            if tc.get("id"):
                                entry["id"] = str(tc["id"])
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                entry["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                entry["arguments"] += str(fn["arguments"])

                if not tool_calls_by_idx or self.mcp_service is None:
                    break

                ordered_calls = [
                    tool_calls_by_idx[i] for i in sorted(tool_calls_by_idx.keys())
                ]
                payload_messages.append(
                    {
                        "role": "assistant",
                        "content": "".join(assistant_text_parts) or None,
                        "tool_calls": [
                            {
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": tc["arguments"],
                                },
                            }
                            for tc in ordered_calls
                        ],
                    }
                )
                for tc in ordered_calls:
                    result = await asyncio.to_thread(
                        self.mcp_service.dispatch_tool, tc["name"], tc["arguments"]
                    )
                    payload_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )

    async def health_check(self) -> ProviderHealth:
        base_url = _normalize_base_url(self.config.base_url)
        if not base_url:
            return ProviderHealth(
                available=False,
                status="unconfigured",
                detail="No base_url configured for OpenAI-compatible provider.",
            )
        try:
            models = await self.list_models()
            return ProviderHealth(
                available=True,
                status="ready",
                detail=f"{base_url} ({len(models)} model{'s' if len(models) != 1 else ''})",
            )
        except Exception as exc:
            return ProviderHealth(
                available=False,
                status="unreachable",
                detail=f"Cannot reach {base_url}/models: {exc}",
            )

    async def list_models(self) -> list[ModelInfo]:
        base_url = _normalize_base_url(self.config.base_url)
        if not base_url:
            return []
        url = f"{base_url}/models"
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()

        items = data.get("data") or []
        models: list[ModelInfo] = []
        for item in items:
            mid = item.get("id")
            if isinstance(mid, str) and mid:
                models.append(ModelInfo(id=mid, label=mid))
        return models

    async def transcribe_image(
        self,
        image_path: Path,
        mime_type: str,
        prompt: str,
        *,
        model: str | None = None,
    ) -> str:
        """Send an OpenAI-compatible multimodal ``image_url`` request."""
        base_url = _normalize_base_url(self.config.base_url)
        if not base_url:
            raise RuntimeError("OpenAI-compatible base_url is not configured.")

        selected_model = (model if model is not None else self.config.model) or ""
        if not selected_model:
            models = await self.list_models()
            if models:
                selected_model = models[0].id
        if not selected_model:
            raise RuntimeError(
                "No model configured or discovered on the OpenAI-compatible endpoint."
            )

        b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        payload = {
            "model": selected_model,
            "stream": False,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                        },
                    ],
                }
            ],
        }
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            resp = await client.post(
                f"{base_url}/chat/completions", headers=self._headers(), json=payload
            )
        if resp.status_code in (400, 404, 415, 422):
            detail = resp.text[:400]
            if any(k in detail.lower() for k in ("image", "vision", "multimodal", "content")):
                raise RuntimeError(
                    f"Model '{selected_model}' on {base_url} does not appear to support image/vision input. "
                    "Switch to a vision-capable model or select `agy` in Settings."
                )
            raise RuntimeError(f"Vision request rejected ({resp.status_code}): {detail}")
        if resp.status_code >= 400:
            raise RuntimeError(f"Vision endpoint returned {resp.status_code}: {resp.text[:400]}")

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("Vision endpoint returned empty choices.")
        content = (choices[0].get("message") or {}).get("content")
        if isinstance(content, list):
            return "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
        return str(content or "")
