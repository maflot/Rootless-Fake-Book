"""FastAPI application factory for Rootless Fake Book."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from rfb.config import RFBConfig, load_config
from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.llm.router import ProviderRouter
from rfb.mcp_server.tools import RFBMcpService
from rfb.renderer.lilypond_svg import LilyPondRenderer
from rfb.routes import (
    chat_router,
    generated_router,
    imports_router,
    library_router,
    voice_router,
)


def create_app(config: RFBConfig | None = None) -> FastAPI:
    """Construct and wire the FastAPI application."""
    cfg = config or load_config()
    cfg.cache_dir.mkdir(parents=True, exist_ok=True)
    cfg.generated_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(
        title="Rootless Fake Book (rfb)",
        version="0.1.0",
        description="Self-hosted digital music stand and harmony-aware jazz practice tutor",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    event_bus = EventBus()
    catalog = LibraryCatalog(cfg)
    mcp_service = RFBMcpService(cfg, catalog, event_bus=event_bus)

    app.state.config = cfg
    app.state.event_bus = event_bus
    app.state.catalog = catalog
    app.state.mcp_service = mcp_service
    app.state.renderer = LilyPondRenderer(cfg)
    app.state.provider_router = ProviderRouter(cfg, mcp_service=mcp_service)

    app.include_router(library_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")
    app.include_router(generated_router, prefix="/api")
    app.include_router(imports_router, prefix="/api")
    app.include_router(voice_router, prefix="/api")

    @app.get("/api/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "library_dir": str(cfg.library_dir),
            "lilypond": cfg.resolve_lilypond_binary() or "missing",
            "active_provider": cfg.llm.active_provider,
        }

    dist_dir = cfg.frontend_dist_dir
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    index_html = dist_dir / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if dist_dir.is_dir() and full_path:
            candidate = (dist_dir / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist_dir):
                return FileResponse(candidate)
        if index_html.is_file():
            return FileResponse(index_html)
        return JSONResponse(
            {
                "name": "Rootless Fake Book (rfb)",
                "status": "backend-only",
                "hint": "Run `pixi run frontend-build` or use Vite dev server (`pixi run dev-frontend`).",
            }
        )

    return app


app = create_app()
