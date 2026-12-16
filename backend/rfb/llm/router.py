"""Runtime provider registry and routing for AI music tutor requests."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from rfb.config import RFBConfig, save_runtime_config
from rfb.llm.agy_provider import AgyProvider
from rfb.llm.base import TutorProvider
from rfb.llm.oauthpy_provider import OauthpyProvider
from rfb.llm.openai_compat_provider import OpenAICompatProvider
from rfb.models import (
    ChatMessage,
    ProviderEntry,
    ProviderHealth,
    ProviderSelectRequest,
    ProvidersResponse,
)

if TYPE_CHECKING:
    from rfb.mcp_server.tools import RFBMcpService


class ProviderRouter:
    """Manages available LLM tutor providers and routes chat streams."""

    def __init__(
        self,
        config: RFBConfig,
        *,
        mcp_service: RFBMcpService | None = None,
    ) -> None:
        self._logger = logging.getLogger(__name__)
        self.config = config
        self.agy = AgyProvider(
            config.llm.agy,
            rfb_root=config.rfb_root,
            server_port=config.server.port,
        )
        self.oauthpy = OauthpyProvider(config.llm.oauthpy, mcp_service=mcp_service)
        self.openai_compat = OpenAICompatProvider(
            config.llm.openai_compat, mcp_service=mcp_service
        )
        self._providers: dict[str, TutorProvider] = {
            "agy": self.agy,
            "oauthpy": self.oauthpy,
            "openai_compat": self.openai_compat,
        }

    def get_provider(self, provider_id: str | None = None) -> TutorProvider:
        key = (provider_id or self.config.llm.active_provider or "agy").strip()
        if key not in self._providers:
            raise ValueError(f"Unknown LLM provider: {key}")
        return self._providers[key]

    def effective_model(self, provider_id: str, override_model: str | None = None) -> str:
        if override_model is not None and override_model != "":
            return override_model
        if provider_id == "agy":
            return self.config.llm.agy.model
        if provider_id == "oauthpy":
            return self.config.llm.oauthpy.model
        if provider_id == "openai_compat":
            return self.config.llm.openai_compat.model
        return ""

    async def get_providers_status(self) -> ProvidersResponse:
        async def _probe(pid: str, prov: TutorProvider) -> ProviderEntry:
            health_task = prov.health_check()
            models_task = prov.list_models()
            health, models = await asyncio.gather(
                health_task, models_task, return_exceptions=True
            )
            if isinstance(health, Exception):
                health = ProviderHealth(
                    available=False, status="error", detail=str(health)
                )
            if isinstance(models, Exception):
                models = []

            extra_cfg: dict[str, Any] = {}
            cur_agent = ""
            supported_agents: list[str] = []
            model_list = list(models) if isinstance(models, list) else []
            if pid == "agy":
                cur_agy = (self.config.llm.agy.model or "").strip()
                if (
                    cur_agy
                    and self.agy._live_models_fetched
                    and model_list
                    and cur_agy not in {m.id for m in model_list}
                ):
                    self._logger.warning(
                        "Configured agy model %r is unavailable; resetting to default.",
                        cur_agy,
                    )
                    self.config.llm.agy.model = ""
            elif pid == "oauthpy":
                cur_agent = self.config.llm.oauthpy.agent
                supported_agents = self.oauthpy.supported_agents()
                extra_cfg = {
                    "agent": cur_agent,
                    "auth_source": self.config.llm.oauthpy.auth_source,
                }
            elif pid == "openai_compat":
                extra_cfg = {
                    "base_url": self.config.llm.openai_compat.base_url,
                    "has_api_key": bool(self.config.llm.openai_compat.api_key),
                }

            return ProviderEntry(
                id=pid,
                label=prov.label,
                active=(pid == self.config.llm.active_provider),
                health=health,
                current_model=self.effective_model(pid),
                current_agent=cur_agent,
                supported_agents=supported_agents,
                models=model_list,
                config=extra_cfg,
            )

        entries = await asyncio.gather(
            *(_probe(pid, prov) for pid, prov in self._providers.items())
        )
        return ProvidersResponse(
            active_provider=self.config.llm.active_provider,
            providers=list(entries),
        )

    def select_provider(self, req: ProviderSelectRequest) -> None:
        self.config.llm.active_provider = req.provider
        if req.provider == "agy" and req.model is not None:
            self.config.llm.agy.model = req.model
        elif req.provider == "oauthpy":
            if req.agent is not None:
                self.config.llm.oauthpy.agent = req.agent
            if req.auth_source is not None:
                self.config.llm.oauthpy.auth_source = req.auth_source
            if req.model is not None:
                self.config.llm.oauthpy.model = req.model
        elif req.provider == "openai_compat":
            if req.base_url is not None:
                self.config.llm.openai_compat.base_url = req.base_url
            if req.api_key is not None:
                self.config.llm.openai_compat.api_key = req.api_key
            if req.model is not None:
                self.config.llm.openai_compat.model = req.model

        if req.persist:
            save_runtime_config(self.config)

    def stream_chat(
        self,
        messages: list[ChatMessage],
        system_prompt: str,
        *,
        provider_id: str | None = None,
        agent: str | None = None,
        model: str | None = None,
    ) -> tuple[str, str, AsyncIterator[str]]:
        pid = (provider_id or self.config.llm.active_provider or "agy").strip()
        prov = self.get_provider(pid)
        effective = self.effective_model(pid, model)
        extra: dict[str, Any] = {}
        if pid == "oauthpy" and agent:
            extra["agent"] = agent
        iterator = prov.stream_chat(
            messages=messages,
            system_prompt=system_prompt,
            model=effective or None,
            **extra,
        )
        return pid, effective, iterator
