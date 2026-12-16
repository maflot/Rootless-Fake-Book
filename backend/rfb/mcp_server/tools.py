"""Shared MCP tool service and OpenAI-compatible function-calling schemas."""

from __future__ import annotations

import json
from typing import Any

from rfb.config import RFBConfig
from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.library.context import build_musical_context
from rfb.mcp_server.sheets import (
    get_generated_sheet,
    patch_generated_sheet,
    render_generated_sheet,
    save_generated_sheet_to_library,
)
from rfb.mcp_server.templates import STYLE_GUIDE, TEMPLATES

OPENAI_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_style_guide",
            "description": (
                "Return the Rootless Fake Book LilyPond style rules (realbook-style.ily conventions, "
                "absolute pitches in PianoStaff, \\rbMark, chordmode syntax)."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_template",
            "description": "Return a valid LilyPond template for a chart type.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": ["lead_sheet", "voicing_sheet", "traversal_drill", "lh_shells"],
                    }
                },
                "required": ["kind"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_pieces",
            "description": "List pieces in the library with piece IDs, keys, tempos, and view names.",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter": {
                        "type": "string",
                        "description": "Optional chapter filter (examples, standards, practice, ...).",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_piece_source",
            "description": "Fetch the raw .ily source and parsed chord progression for a piece ID.",
            "parameters": {
                "type": "object",
                "properties": {"piece_id": {"type": "string"}},
                "required": ["piece_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "render_sheet",
            "description": (
                "Compile LilyPond markup into SVG pages and display the new sheet immediately in rfb. "
                "Do NOT include style/realbook-style.ily. If ok is false, inspect errors and retry."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Sheet title"},
                    "lilypond_body": {
                        "type": "string",
                        "description": "Valid LilyPond \\bookpart { ... } or \\score { ... } body",
                    },
                    "subtitle": {"type": "string", "description": "Optional subtitle"},
                    "base_piece_id": {
                        "type": "string",
                        "description": "Optional source piece ID this drill derives from",
                    },
                    "open_in_pane": {
                        "type": "integer",
                        "description": "Pane index to open in (default 2)",
                        "default": 2,
                    },
                },
                "required": ["title", "lilypond_body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "patch_sheet",
            "description": (
                "Update an existing generated or imported .ily sheet IN PLACE without creating a duplicate. "
                "Prefer this when fixing bars or chords on an active generated sheet."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sheet_id": {
                        "type": "string",
                        "description": "Existing generated sheet ID to update in place",
                    },
                    "updated_lilypond_body": {
                        "type": "string",
                        "description": "Complete updated LilyPond \\bookpart { ... } or \\score { ... } body",
                    },
                    "title": {"type": "string", "description": "Optional updated title"},
                    "subtitle": {"type": "string", "description": "Optional updated subtitle"},
                },
                "required": ["sheet_id", "updated_lilypond_body"],
            },
        },
    },
]


class RFBMcpService:
    """In-process and MCP-exposed implementation of ``rfb-mcp`` tools & resources."""

    def __init__(
        self,
        config: RFBConfig,
        catalog: LibraryCatalog,
        *,
        event_bus: EventBus | None = None,
        notify_api_url: str | None = None,
    ) -> None:
        self.config = config
        self.catalog = catalog
        self.event_bus = event_bus
        self.notify_api_url = notify_api_url

    def get_style_guide(self) -> str:
        return STYLE_GUIDE

    def get_template(self, kind: str) -> str:
        if kind not in TEMPLATES:
            raise ValueError(
                f"Unknown template kind {kind!r}; expected one of {sorted(TEMPLATES.keys())}"
            )
        return TEMPLATES[kind]

    def list_pieces(self, chapter: str | None = None) -> list[dict[str, Any]]:
        cat = self.catalog.list_catalog()
        pieces = cat.pieces
        if chapter:
            c_norm = chapter.strip().lower()
            pieces = [p for p in pieces if p.chapter.lower() == c_norm]
        return [
            {
                "id": p.id,
                "title": p.title,
                "chapter": p.chapter,
                "key": p.key,
                "time_signature": p.time_signature,
                "tempo": p.tempo,
                "views": p.views,
                "source_type": p.source_type,
            }
            for p in pieces
        ]

    def get_piece_source(self, piece_id: str) -> dict[str, Any]:
        rec = self.catalog.get_record(piece_id)
        if rec is None:
            info = get_generated_sheet(self.config, piece_id)
            if info is not None:
                ily_path = (self.config.generated_dir / info.sheet_id / "sheet.ily").resolve()
                raw_gen = ily_path.read_text(encoding="utf-8") if ily_path.is_file() else ""
                return {
                    "piece_id": info.sheet_id,
                    "title": info.title,
                    "key": "",
                    "time_signature": "",
                    "chords_summary": "",
                    "ily_source": raw_gen,
                }
            raise ValueError(f"Piece not found: {piece_id}")
        raw = ""
        if rec.summary.source_type == "lilypond" and rec.source_path.is_file():
            raw = rec.source_path.read_text(encoding="utf-8")
        chords = build_musical_context(rec, mode="chords")
        return {
            "piece_id": piece_id,
            "title": rec.summary.title,
            "key": rec.summary.key,
            "time_signature": rec.summary.time_signature,
            "chords_summary": chords,
            "ily_source": raw,
        }

    def render_sheet(
        self,
        *,
        title: str,
        lilypond_body: str,
        subtitle: str = "",
        base_piece_id: str | None = None,
        open_in_pane: int = 2,
        sheet_id: str | None = None,
    ) -> dict[str, Any]:
        return render_generated_sheet(
            self.config,
            title=title,
            lilypond_body=lilypond_body,
            subtitle=subtitle,
            base_piece_id=base_piece_id,
            open_in_pane=open_in_pane,
            sheet_id=sheet_id,
            event_bus=self.event_bus,
            notify_api_url=self.notify_api_url,
        )

    def patch_sheet(
        self,
        *,
        sheet_id: str,
        updated_lilypond_body: str,
        title: str | None = None,
        subtitle: str | None = None,
    ) -> dict[str, Any]:
        return patch_generated_sheet(
            self.config,
            sheet_id=sheet_id,
            updated_lilypond_body=updated_lilypond_body,
            title=title,
            subtitle=subtitle,
            event_bus=self.event_bus,
            notify_api_url=self.notify_api_url,
        )

    def save_sheet_to_library(
        self,
        *,
        sheet_id: str,
        destination: str = "practice",
        filename: str | None = None,
        append_to_piece_id: str | None = None,
    ) -> dict[str, Any]:
        return save_generated_sheet_to_library(
            self.config,
            self.catalog,
            sheet_id=sheet_id,
            destination=destination,
            filename=filename,
            append_to_piece_id=append_to_piece_id,
            event_bus=self.event_bus,
            notify_api_url=self.notify_api_url,
        )

    def dispatch_tool(self, name: str, arguments: dict[str, Any] | str) -> dict[str, Any]:
        """Dispatch an LLM tool call by name and JSON/dict arguments."""
        if isinstance(arguments, str):
            try:
                args = json.loads(arguments) if arguments.strip() else {}
            except json.JSONDecodeError as exc:
                return {"ok": False, "errors": f"Invalid JSON tool arguments: {exc}"}
        else:
            args = dict(arguments or {})

        try:
            if name == "get_style_guide":
                return {"ok": True, "style_guide": self.get_style_guide()}
            if name == "get_template":
                return {"ok": True, "template": self.get_template(str(args.get("kind", "")))}
            if name == "list_pieces":
                return {"ok": True, "pieces": self.list_pieces(args.get("chapter"))}
            if name == "get_piece_source":
                return {"ok": True, **self.get_piece_source(str(args.get("piece_id", "")))}
            if name == "render_sheet":
                return self.render_sheet(
                    title=str(args.get("title", "Untitled Sheet")),
                    lilypond_body=str(args.get("lilypond_body", "")),
                    subtitle=str(args.get("subtitle", "")),
                    base_piece_id=args.get("base_piece_id"),
                    open_in_pane=int(args.get("open_in_pane", 2)),
                    sheet_id=args.get("sheet_id"),
                )
            if name == "patch_sheet":
                return self.patch_sheet(
                    sheet_id=str(args.get("sheet_id", "")),
                    updated_lilypond_body=str(args.get("updated_lilypond_body", "")),
                    title=args.get("title"),
                    subtitle=args.get("subtitle"),
                )
            if name == "save_sheet_to_library":
                return self.save_sheet_to_library(
                    sheet_id=str(args.get("sheet_id", "")),
                    destination=str(args.get("destination", "practice")),
                    filename=args.get("filename"),
                    append_to_piece_id=args.get("append_to_piece_id"),
                )
            return {"ok": False, "errors": f"Unknown tool: {name}"}
        except Exception as exc:
            return {"ok": False, "errors": str(exc)}
