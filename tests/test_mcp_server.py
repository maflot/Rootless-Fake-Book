"""Tests for rfb-mcp FastMCP server, LilyPond wrapping/rendering, and safe library saves."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rfb.app import create_app
from rfb.config import RFBConfig, load_config
from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.mcp_server.server import create_mcp_server
from rfb.mcp_server.sheets import (
    render_generated_sheet,
    save_generated_sheet_to_library,
    wrap_lilypond_body,
)
from rfb.mcp_server.templates import TEMPLATES


def test_wrap_lilypond_body_handles_bookpart_score_and_includes() -> None:
    raw_score = r"""
\include "style/realbook-style.ily"
\score {
  \new Staff { c'1 }
}
"""
    wrapped = wrap_lilypond_body("Test Drill", raw_score, subtitle="Rootless")
    assert '\\version "2.24.0"' in wrapped
    assert '\\include "style/realbook-style.ily"' not in wrapped
    assert 'title = "Test Drill"' in wrapped
    assert 'subtitle = "Rootless"' in wrapped
    assert "\\bookpart" in wrapped

    bookpart_in = r"""
\bookpart {
  \score {
    \new Staff { d'1 }
  }
}
"""
    wrapped_bp = wrap_lilypond_body("Bookpart Title", bookpart_in)
    assert wrapped_bp.count("\\bookpart") == 1
    assert 'title = "Bookpart Title"' in wrapped_bp


def test_render_generated_sheet_success_and_error(
    isolated_config: RFBConfig, tmp_path: Path
) -> None:
    cfg = isolated_config.model_copy(deep=True)
    cfg.rfb_root = tmp_path

    bus = EventBus()
    # Valid template compiles cleanly via LilyPond Cairo-SVG
    res = render_generated_sheet(
        cfg,
        title="Turnaround Bridge Drill",
        subtitle="Type A/B Rootless",
        lilypond_body=TEMPLATES["voicing_sheet"],
        base_piece_id="examples__ii_v_i_study",
        event_bus=bus,
    )
    assert res["ok"] is True
    assert res["pages"] == 1
    sheet_id = res["sheet_id"]
    assert res["urls"] == [f"/api/generated/{sheet_id}/pages/1.svg"]
    assert (cfg.generated_dir / sheet_id / "page-1.svg").is_file()
    assert (cfg.generated_dir / sheet_id / "sheet.ily").is_file()

    # Deliberately broken LilyPond returns ok=False + cleaned stderr
    bad = render_generated_sheet(
        cfg,
        title="Broken Chart",
        lilypond_body=r"\score { \new Staff { \nonExistentCommandBlah c'1 } }",
    )
    assert bad["ok"] is False
    assert "errors" in bad
    assert len(bad["errors"]) > 0
    assert str(tmp_path) not in bad["errors"]


def test_save_generated_sheet_path_traversal_and_append(
    library_dir: Path, rfb_root: Path, tmp_path: Path
) -> None:
    temp_lib = tmp_path / "library"
    shutil.copytree(library_dir, temp_lib)

    cfg = load_config(rfb_root).model_copy(deep=True)
    cfg.rfb_root = tmp_path
    cfg.library.root = str(temp_lib)
    cfg.library.cache_dir = str(tmp_path / "cache")

    catalog = LibraryCatalog(cfg)
    rendered = render_generated_sheet(
        cfg,
        title="Custom ii-V Drill",
        lilypond_body=TEMPLATES["lh_shells"],
    )
    assert rendered["ok"] is True
    sheet_id = rendered["sheet_id"]

    # Reject path traversal and invalid destinations/filenames
    with pytest.raises(ValueError):
        save_generated_sheet_to_library(cfg, catalog, sheet_id="../escape")
    with pytest.raises(ValueError):
        save_generated_sheet_to_library(
            cfg, catalog, sheet_id=sheet_id, destination="../outside"
        )
    with pytest.raises(ValueError):
        save_generated_sheet_to_library(
            cfg, catalog, sheet_id=sheet_id, destination="songs/standards/../../evil"
        )
    with pytest.raises(ValueError):
        save_generated_sheet_to_library(
            cfg, catalog, sheet_id=sheet_id, destination="practice", filename="../bad.ily"
        )
    with pytest.raises(ValueError):
        save_generated_sheet_to_library(
            cfg, catalog, sheet_id=sheet_id, destination="practice", filename="_template.ily"
        )

    # Valid save to practice/
    saved = save_generated_sheet_to_library(
        cfg,
        catalog,
        sheet_id=sheet_id,
        destination="practice",
        filename="custom_ii_v_drill",
    )
    assert saved["ok"] is True
    assert saved["saved_path"] == "practice/custom_ii_v_drill.ily"
    assert saved["piece_id"] == "practice__custom_ii_v_drill"
    assert (temp_lib / "practice" / "custom_ii_v_drill.ily").is_file()
    assert catalog.get_record("practice__custom_ii_v_drill") is not None

    # Append \bookpart to an existing piece in temp_lib
    appended = save_generated_sheet_to_library(
        cfg,
        catalog,
        sheet_id=sheet_id,
        append_to_piece_id="examples__jazz_blues_etude",
    )
    assert appended["ok"] is True
    assert appended["appended"] is True
    rec = catalog.get_record("examples__jazz_blues_etude")
    assert rec is not None and rec.parsed is not None
    assert len(rec.parsed.views) == 3


def test_generated_api_routes_and_fastmcp_registration(
    isolated_config: RFBConfig, tmp_path: Path
) -> None:
    cfg = isolated_config.model_copy(deep=True)
    cfg.rfb_root = tmp_path

    # Verify FastMCP registers expected tools and resources cleanly
    mcp = create_mcp_server(cfg, catalog=LibraryCatalog(cfg), event_bus=EventBus())
    assert mcp.name == "rfb-mcp"

    app = create_app(cfg)
    client = TestClient(app)

    res = render_generated_sheet(
        cfg,
        title="API Smoke Sheet",
        lilypond_body=TEMPLATES["traversal_drill"],
        event_bus=app.state.event_bus,
    )
    assert res["ok"] is True
    sheet_id = res["sheet_id"]

    listed = client.get("/api/generated")
    assert listed.status_code == 200
    assert any(item["sheet_id"] == sheet_id for item in listed.json())

    svg = client.get(f"/api/generated/{sheet_id}/pages/1.svg")
    assert svg.status_code == 200
    assert "image/svg+xml" in svg.headers["content-type"]

    notify = client.post(
        "/api/generated/notify",
        json={
            "sheet_id": sheet_id,
            "title": "API Smoke Sheet",
            "subtitle": "",
            "base_piece_id": None,
            "open_in_pane": 2,
            "created_at": "2026-12-15T00:00:00Z",
            "pages": 1,
            "urls": [f"/api/generated/{sheet_id}/pages/1.svg"],
            "saved_to": None,
        },
    )
    assert notify.status_code == 200
    assert notify.json() == {"ok": True}
