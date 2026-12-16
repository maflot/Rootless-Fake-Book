"""Configuration loading and persistence for Rootless Fake Book."""

from __future__ import annotations

import os
import shutil
import tomllib
from pathlib import Path
from typing import Any, Literal

import tomli_w
from pydantic import BaseModel, Field


def find_rfb_root() -> Path:
    """Locate the ``rfb/`` root directory."""
    env_root = os.environ.get("RFB_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def _load_dotenv(dotenv_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8420
    ssl_certfile: str = ""
    ssl_keyfile: str = ""


class LibraryConfig(BaseModel):
    root: str = "library"
    cache_dir: str = ".cache"
    lilypond_binary: str = ""


class AgyConfig(BaseModel):
    binary: str = ""
    model: str = ""
    effort: str = ""
    timeout: float = 120.0


class OauthpyConfig(BaseModel):
    agent: str = "agy"
    auth_source: str = "auto"
    model: str = ""
    timeout: float = 120.0


class OpenAICompatConfig(BaseModel):
    base_url: str = "http://localhost:11434/v1"
    api_key: str = ""
    model: str = ""
    timeout: float = 120.0


class LLMConfig(BaseModel):
    active_provider: str = "agy"
    response_style: Literal["brief", "detailed", "spoken"] = "brief"
    agy: AgyConfig = Field(default_factory=AgyConfig)
    oauthpy: OauthpyConfig = Field(default_factory=OauthpyConfig)
    openai_compat: OpenAICompatConfig = Field(default_factory=OpenAICompatConfig)


class RFBConfig(BaseModel):
    rfb_root: Path = Field(default_factory=find_rfb_root)
    config_path: Path | None = None
    server: ServerConfig = Field(default_factory=ServerConfig)
    library: LibraryConfig = Field(default_factory=LibraryConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)

    @property
    def library_dir(self) -> Path:
        p = Path(self.library.root)
        return p if p.is_absolute() else (self.rfb_root / p).resolve()

    @property
    def cache_dir(self) -> Path:
        p = Path(self.library.cache_dir)
        return p if p.is_absolute() else (self.rfb_root / p).resolve()

    @property
    def generated_dir(self) -> Path:
        return (self.rfb_root / ".generated").resolve()

    @property
    def frontend_dist_dir(self) -> Path:
        return (self.rfb_root / "frontend" / "dist").resolve()

    def resolve_lilypond_binary(self) -> str | None:
        if self.library.lilypond_binary:
            return self.library.lilypond_binary
        found = shutil.which("lilypond")
        if found:
            return found
        homebrew = Path("/opt/homebrew/bin/lilypond")
        if homebrew.exists():
            return str(homebrew)
        return None


def load_config(rfb_root: Path | None = None) -> RFBConfig:
    """Load configuration from ``rfb.toml``, ``.env``, and environment variables."""
    root = (rfb_root or find_rfb_root()).resolve()
    toml_path = root / "rfb.toml"
    data: dict[str, Any] = {}
    if toml_path.is_file():
        with toml_path.open("rb") as f:
            data = tomllib.load(f)

    dotenv = _load_dotenv(root / ".env")

    def env_get(name: str) -> str | None:
        return os.environ.get(name) if name in os.environ else dotenv.get(name)

    server_data = dict(data.get("server", {}))
    library_data = dict(data.get("library", {}))
    llm_data = dict(data.get("llm", {}))
    agy_data = dict(llm_data.get("agy", {}))
    oauthpy_data = dict(llm_data.get("oauthpy", {}))
    openai_data = dict(llm_data.get("openai_compat", {}))

    if (v := env_get("RFB_HOST")) is not None and v != "":
        server_data["host"] = v
    if (v := env_get("RFB_PORT")) is not None and v != "":
        server_data["port"] = int(v)
    if (v := env_get("RFB_SSL_CERTFILE")) is not None and v != "":
        server_data["ssl_certfile"] = v
    if (v := env_get("RFB_SSL_KEYFILE")) is not None and v != "":
        server_data["ssl_keyfile"] = v

    if (v := env_get("RFB_LIBRARY_ROOT")) is not None and v != "":
        library_data["root"] = v
    if (v := env_get("RFB_CACHE_DIR")) is not None and v != "":
        library_data["cache_dir"] = v
    if (v := env_get("RFB_LILYPOND_BINARY")) is not None and v != "":
        library_data["lilypond_binary"] = v

    if (v := env_get("RFB_ACTIVE_PROVIDER")) is not None and v != "":
        llm_data["active_provider"] = v
    if (v := env_get("RFB_RESPONSE_STYLE")) is not None and v.strip() in ("brief", "detailed", "spoken"):
        llm_data["response_style"] = v.strip()
    if (v := env_get("RFB_AGY_BINARY")) is not None and v != "":
        agy_data["binary"] = v
    if (v := env_get("RFB_AGY_MODEL")) is not None:
        agy_data["model"] = v
    if (v := env_get("RFB_AGY_EFFORT")) is not None:
        agy_data["effort"] = v
    if (v := env_get("RFB_OAUTHPY_AGENT")) is not None and v != "":
        oauthpy_data["agent"] = v
    if (v := env_get("RFB_OAUTHPY_AUTH_SOURCE")) is not None and v != "":
        oauthpy_data["auth_source"] = v
    if (v := env_get("RFB_OAUTHPY_MODEL")) is not None:
        oauthpy_data["model"] = v
    if (v := env_get("RFB_OPENAI_BASE_URL")) is not None and v != "":
        openai_data["base_url"] = v
    if (v := env_get("RFB_OPENAI_API_KEY")) is not None:
        openai_data["api_key"] = v
    if (v := env_get("RFB_OPENAI_MODEL")) is not None:
        openai_data["model"] = v

    llm_data["agy"] = agy_data
    llm_data["oauthpy"] = oauthpy_data
    llm_data["openai_compat"] = openai_data

    return RFBConfig(
        rfb_root=root,
        config_path=toml_path,
        server=ServerConfig(**server_data),
        library=LibraryConfig(**library_data),
        llm=LLMConfig(**llm_data),
    )


def save_runtime_config(config: RFBConfig) -> None:
    """Persist runtime server/library/LLM configuration back to ``rfb.toml``."""
    target = config.config_path or (config.rfb_root / "rfb.toml")
    payload = {
        "server": config.server.model_dump(),
        "library": config.library.model_dump(),
        "llm": {
            "active_provider": config.llm.active_provider,
            "response_style": config.llm.response_style,
            "agy": config.llm.agy.model_dump(),
            "oauthpy": config.llm.oauthpy.model_dump(),
            "openai_compat": config.llm.openai_compat.model_dump(),
        },
    }
    target.write_text(tomli_w.dumps(payload), encoding="utf-8")
