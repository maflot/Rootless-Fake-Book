"""MCPServer instance exposing Rootless Fake Book resources and LilyPond tools."""

from __future__ import annotations

import asyncio
import os
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # mcp 1.x compatibility
    from mcp.server.fastmcp import FastMCP as MCPServer

from rfb.config import RFBConfig, load_config
from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.mcp_server.tools import RFBMcpService


def create_mcp_server(
    config: RFBConfig | None = None,
    *,
    catalog: LibraryCatalog | None = None,
    event_bus: EventBus | None = None,
    notify_api_url: str | None = None,
) -> MCPServer:
    """Create a configured ``MCPServer`` instance for ``rfb-mcp``."""
    cfg = config or load_config()
    cat = catalog or LibraryCatalog(cfg)
    api_url = notify_api_url
    if api_url is None and event_bus is None:
        api_url = os.environ.get("RFB_API_URL", f"http://127.0.0.1:{cfg.server.port}")

    service = RFBMcpService(
        cfg,
        cat,
        event_bus=event_bus,
        notify_api_url=api_url,
    )

    mcp = MCPServer(
        name="rfb-mcp",
        instructions=(
            "Rootless Fake Book LilyPond score generator. Read `rfb://style-guide` or "
            "`rfb://templates/{kind}` before compiling new sheets with `render_sheet`."
        ),
    )

    @mcp.resource("rfb://style-guide")
    def style_guide_resource() -> str:
        """Concise LilyPond conventions matching library/style/realbook-style.ily."""
        return service.get_style_guide()

    @mcp.resource("rfb://templates/{kind}")
    def template_resource(kind: str) -> str:
        """Ready-to-fill LilyPond templates: lead_sheet, voicing_sheet, traversal_drill, lh_shells."""
        return service.get_template(kind)

    @mcp.tool()
    def list_pieces(chapter: str | None = None) -> list[dict[str, Any]]:
        """List catalog pieces with their IDs, keys, tempos, and view titles."""
        return service.list_pieces(chapter=chapter)

    @mcp.tool()
    def get_piece_source(piece_id: str) -> dict[str, Any]:
        """Return the raw .ily source and parsed chord progression for a piece ID."""
        return service.get_piece_source(piece_id)

    @mcp.tool()
    async def render_sheet(
        title: str,
        lilypond_body: str,
        subtitle: str = "",
        base_piece_id: str | None = None,
        open_in_pane: int = 2,
        sheet_id: str | None = None,
    ) -> dict[str, Any]:
        """Compile a LilyPond sheet to Cairo-SVG pages and push it live to the rfb UI.

        Do NOT include `\\include "style/realbook-style.ily"` in `lilypond_body`.
        Pass `sheet_id` to update an existing sheet in place, or use `patch_sheet`.
        If `ok` is false, inspect `errors`, fix the LilyPond syntax, and retry.
        """
        return await asyncio.to_thread(
            service.render_sheet,
            title=title,
            lilypond_body=lilypond_body,
            subtitle=subtitle,
            base_piece_id=base_piece_id,
            open_in_pane=open_in_pane,
            sheet_id=sheet_id,
        )

    @mcp.tool()
    async def patch_sheet(
        sheet_id: str,
        updated_lilypond_body: str,
        title: str | None = None,
        subtitle: str | None = None,
    ) -> dict[str, Any]:
        """Update an existing generated/imported sheet in place and push refreshed SVGs to UI."""
        return await asyncio.to_thread(
            service.patch_sheet,
            sheet_id=sheet_id,
            updated_lilypond_body=updated_lilypond_body,
            title=title,
            subtitle=subtitle,
        )

    @mcp.tool()
    def save_sheet_to_library(
        sheet_id: str,
        destination: str = "practice",
        filename: str | None = None,
        append_to_piece_id: str | None = None,
    ) -> dict[str, Any]:
        """Save a generated scratch sheet into `library/practice/` or `library/songs/<chapter>/`,
        or append its `\\bookpart` onto an existing piece.
        """
        return service.save_sheet_to_library(
            sheet_id=sheet_id,
            destination=destination,
            filename=filename,
            append_to_piece_id=append_to_piece_id,
        )

    return mcp
