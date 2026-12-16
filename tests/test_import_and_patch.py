"""Tests for direct image -> LilyPond import pipeline, bar-check retry, and patch_sheet."""

from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from rfb.app import create_app
from rfb.config import RFBConfig, load_config
from rfb.events import EventBus
from rfb.importer import ImageTooLargeError, validate_image_bytes
from rfb.library.catalog import LibraryCatalog
from rfb.mcp_server.sheets import patch_generated_sheet, render_generated_sheet
from rfb.mcp_server.templates import TEMPLATES
from rfb.mcp_server.tools import RFBMcpService

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_validate_image_bytes_limits_and_signatures() -> None:
    mime, ext = validate_image_bytes(PNG_1X1, "image/png", "chart.png")
    assert (mime, ext) == ("image/png", ".png")

    with pytest.raises(ValueError, match="empty"):
        validate_image_bytes(b"", "image/png", "empty.png")

    with pytest.raises(ValueError, match="Unsupported content type"):
        validate_image_bytes(PNG_1X1, "application/pdf", "chart.pdf")

    with pytest.raises(ValueError, match="Invalid image file signature"):
        validate_image_bytes(b"not-a-real-png", "image/png", "fake.png")

    with pytest.raises(ImageTooLargeError, match="15 MB"):
        validate_image_bytes(
            b"\x89PNG\r\n\x1a\n" + b"0" * (15 * 1024 * 1024 + 10), "image/png", "big.png"
        )


def test_patch_sheet_updates_in_place_and_preserves_source_image(
    isolated_config: RFBConfig, tmp_path: Path
) -> None:
    if not isolated_config.resolve_lilypond_binary():
        pytest.skip("LilyPond binary not installed")

    cfg = isolated_config.model_copy(deep=True)
    cfg.rfb_root = tmp_path

    res = render_generated_sheet(
        cfg,
        title="Modal Etude Import",
        lilypond_body=TEMPLATES["lead_sheet"],
        chapter="standards",
        source_image_url="/api/generated/initial/source",
    )
    assert res["ok"] is True
    sheet_id = res["sheet_id"]
    assert res["version"] == 1

    # Stage a source.png alongside the generated sheet to ensure patching preserves it
    src_img = cfg.generated_dir / sheet_id / "source.png"
    src_img.write_bytes(PNG_1X1)

    updated_body = r"""
\bookpart {
  \header {
    title = "Modal Etude Import"
    composer = "RFB Demo"
    tagline = ##f
  }
  \score {
    <<
      \new ChordNames \chordmode { c1:m7 | f1:m7 | d1:m7.5- | g1:7.9- | }
      \new Staff { \clef treble \key c \minor \time 4/4 g'1 | aes'1 | d'1 | g'1 \bar "|." }
    >>
  }
}
"""
    patched = patch_generated_sheet(
        cfg,
        sheet_id=sheet_id,
        updated_lilypond_body=updated_body,
        event_bus=EventBus(),
    )
    assert patched["ok"] is True
    assert patched["sheet_id"] == sheet_id
    assert patched["version"] == 2
    assert "?v=2" in patched["urls"][0]
    assert src_img.is_file()
    assert patched["sheet"]["source_image_url"] == "/api/generated/initial/source"
    assert (cfg.generated_dir / sheet_id / "regions.json").is_file()

    # Also test RFBMcpService dispatch_tool("patch_sheet", ...)
    svc = RFBMcpService(cfg, LibraryCatalog(cfg))
    via_tool = svc.dispatch_tool(
        "patch_sheet",
        {"sheet_id": sheet_id, "updated_lilypond_body": updated_body},
    )
    assert via_tool["ok"] is True
    assert via_tool["sheet_id"] == sheet_id
    assert via_tool["version"] == 3


def test_import_image_sse_self_heals_barchecks_and_saves_to_library(
    library_dir: Path, rfb_root: Path, tmp_path: Path
) -> None:
    cfg = load_config(rfb_root).model_copy(deep=True)
    if not cfg.resolve_lilypond_binary():
        pytest.skip("LilyPond binary not installed")

    temp_lib = tmp_path / "library"
    shutil.copytree(library_dir, temp_lib)
    cfg.rfb_root = tmp_path
    cfg.library.root = str(temp_lib)
    cfg.library.cache_dir = str(tmp_path / "cache")

    app = create_app(cfg)
    client = TestClient(app)

    # Reject bogus non-image upload
    bad_resp = client.post(
        "/api/import/image",
        files={"file": ("not_image.png", b"hello-world", "image/png")},
    )
    assert bad_resp.status_code == 400

    # Mock active provider vision transcription: attempt 1 has bar check mismatch, attempt 2 succeeds
    calls: list[str] = []
    barcheck_broken = r"""```lilypond
\version "2.24.0"
\bookpart {
  \header { title = "Minor Blues Import" tagline = ##f }
  \score {
    <<
      \new ChordNames \chordmode { c1:m7 | g1:7 | }
      \new Staff { \clef treble \time 4/4 c'4 d'4 | e'1 \bar "|." }
    >>
  }
}
```"""
    fixed_chart = r"""```lilypond
\version "2.24.0"
\bookpart {
  \tocItem \markup { \hspace #2 "Minor Blues Import" }
  \header { title = "Minor Blues Import" composer = "RFB Demo" tagline = ##f }
  \score {
    <<
      \new ChordNames \chordmode { c1:m7 | g1:7 | }
      \new Staff { \clef treble \time 4/4 c'2 d'2 | e'1 \bar "|." }
    >>
  }
}
```"""

    async def fake_transcribe_image(
        image_path: Path, mime_type: str, prompt: str, *, model: str | None = None
    ) -> str:
        assert image_path.is_file()
        assert mime_type == "image/png"
        calls.append(prompt)
        return barcheck_broken if len(calls) == 1 else fixed_chart

    app.state.provider_router.get_provider("agy").transcribe_image = fake_transcribe_image  # type: ignore[attr-defined]

    resp = client.post(
        "/api/import/image",
        data={"chapter": "standards", "instructions": "melody + chords only"},
        files={"file": ("minor_blues_scan.png", PNG_1X1, "image/png")},
    )
    assert resp.status_code == 200
    body = resp.text
    assert '"stage": "transcribing"' in body
    assert '"stage": "fixing"' in body
    assert "event: ready" in body
    assert len(calls) == 2
    assert "bar check failed" in calls[1].lower()

    # Parse final ready payload from SSE stream
    ready_payload: dict[str, Any] = {}
    for block in body.strip().split("\n\n"):
        if "event: ready" in block:
            for line in block.splitlines():
                if line.startswith("data:"):
                    ready_payload = json.loads(line[5:].strip())
    sheet_id = ready_payload["sheet_id"]
    assert ready_payload["title"] == "Minor Blues Import"
    assert ready_payload["chapter"] == "standards"
    assert ready_payload["source_image_url"] == f"/api/generated/{sheet_id}/source"

    # Source endpoint returns staged PNG, lilypond endpoint returns .ily, regions endpoint works
    src_resp = client.get(f"/api/generated/{sheet_id}/source")
    assert src_resp.status_code == 200
    assert src_resp.headers["content-type"] == "image/png"

    ly_resp = client.get(f"/api/generated/{sheet_id}/lilypond")
    assert ly_resp.status_code == 200
    assert "Minor Blues Import" in ly_resp.text

    reg_resp = client.get(f"/api/generated/{sheet_id}/regions")
    assert reg_resp.status_code == 200
    assert len(reg_resp.json()["pages"]) == 1

    # Patch endpoint updates sheet cleanly in place
    clean_fixed = fixed_chart.removeprefix("```lilypond\n").removesuffix("```")
    patch_resp = client.post(
        f"/api/generated/{sheet_id}/patch",
        json={"updated_lilypond_body": clean_fixed},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["version"] == 2

    # Save promotes verified sheet to library/songs/standards/ and updates catalog
    save_resp = client.post(
        f"/api/generated/{sheet_id}/save",
        json={"destination": "songs/standards"},
    )
    assert save_resp.status_code == 200
    saved_path = save_resp.json()["saved_path"]
    assert saved_path.startswith("songs/standards/")
    assert (temp_lib / saved_path).is_file()
    cat_ids = {p["id"] for p in client.get("/api/catalog").json()["pieces"]}
    assert save_resp.json()["piece_id"] in cat_ids
