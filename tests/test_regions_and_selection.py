"""Tests for LilyPond region geometry extraction, bar slicing, and chat selection injection."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from rfb.app import create_app
from rfb.config import RFBConfig
from rfb.library.catalog import LibraryCatalog
from rfb.mcp_server.sheets import render_generated_sheet
from rfb.mcp_server.templates import TEMPLATES
from rfb.parser.lilypond import slice_bars
from rfb.renderer.lilypond_svg import LilyPondRenderer
from rfb.renderer.regions import build_regions_document


def _assert_valid_regions_doc(doc: dict[str, Any], expected_pages: int | None = None) -> None:
    pages = doc.get("pages", [])
    assert isinstance(pages, list) and len(pages) >= 1
    if expected_pages is not None:
        assert len(pages) == expected_pages

    for page in pages:
        systems = page.get("systems", [])
        assert len(systems) >= 1, f"Page {page.get('page')} yielded zero systems"
        prev_y1 = 0.0
        for sys in systems:
            sx, sy, sw, sh = sys["bbox"]
            assert 0.0 <= sx <= 1.0 and 0.0 <= sy <= 1.0
            assert 0.0 < sw <= 1.0 and 0.0 < sh <= 1.0
            assert sx + sw <= 1.0001 and sy + sh <= 1.0001
            assert sy >= prev_y1 - 1e-4, f"Systems overlap vertically: {prev_y1} > {sy}"
            prev_y1 = sy + sh

            bars = sys.get("bars", [])
            assert len(bars) >= 1
            prev_bx1 = 0.0
            for bar in bars:
                bx, by, bw, bh = bar["bbox"]
                assert 0.0 <= bx <= 1.0 and 0.0 <= by <= 1.0
                assert 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0
                assert bx + bw <= 1.0001 and by + bh <= 1.0001
                assert bx >= prev_bx1 - 1e-4, f"Bars overlap horizontally: {prev_bx1} > {bx}"
                prev_bx1 = bx + bw


@pytest.mark.asyncio
async def test_region_extractor_demo_charts_and_svg_fallback(
    isolated_config: RFBConfig,
) -> None:
    if not isolated_config.resolve_lilypond_binary():
        pytest.skip("LilyPond binary not installed")

    catalog = LibraryCatalog(isolated_config)
    renderer = LilyPondRenderer(isolated_config)

    expectations = {
        "examples__greensleeves_jazz_waltz": 3,
        "examples__ii_v_i_study": 3,
        "examples__jazz_blues_etude": 2,
    }

    study_svgs: list[Path] = []
    study_doc: dict[str, Any] = {}
    blues_doc: dict[str, Any] = {}

    for piece_id, page_count in expectations.items():
        rec = catalog.get_record(piece_id)
        assert rec is not None and rec.parsed is not None
        res = await renderer.render_piece(piece_id, rec.source_path, rec.parsed.views)
        assert res.page_count == page_count
        assert f"/api/pieces/{piece_id}/regions" in res.regions_url

        cache_dir = isolated_config.cache_dir / piece_id / res.sha256
        regions_path = cache_dir / "regions.json"
        assert regions_path.is_file()
        doc = json.loads(regions_path.read_text(encoding="utf-8"))
        _assert_valid_regions_doc(doc, expected_pages=page_count)

        if piece_id == "examples__ii_v_i_study":
            study_doc = doc
            study_svgs = [cache_dir / f"page-{i}.svg" for i in range(1, page_count + 1)]
        elif piece_id == "examples__jazz_blues_etude":
            blues_doc = doc

    # ii-V-I Study Page 1: 16 full bars, section A bars 1..8, section B bars 9..16
    p1_bars = [b for s in study_doc["pages"][0]["systems"] for b in s["bars"]]
    assert [b["bar"] for b in p1_bars] == list(range(1, 17))
    assert p1_bars[0]["section"] == "A"
    assert "Dm7" in p1_bars[0]["chords"]
    bar9 = next(b for b in p1_bars if b["bar"] == 9)
    assert bar9["section"] == "B"
    assert "Cm7" in bar9["chords"]
    bar15 = next(b for b in p1_bars if b["bar"] == 15)
    assert bar15["chords"] == "Dm7 → G7"

    # Jazz Blues Etude Page 1: pickup bar 0 + bars 1..12
    blues_bars = [b for s in blues_doc["pages"][0]["systems"] for b in s["bars"]]
    assert [b["bar"] for b in blues_bars] == list(range(0, 13))
    bar8 = next(b for b in blues_bars if b["bar"] == 8)
    assert bar8["section"] == "B"
    assert "Am7" in bar8["chords"]

    # SVG fallback also detects systems & bars when JSONL is absent
    fallback_doc = build_regions_document(None, study_svgs[:1])
    _assert_valid_regions_doc(fallback_doc, expected_pages=1)


def test_slice_bars_accuracy_demo_charts_and_dual_tracks(library_dir: Path) -> None:
    study_src = (library_dir / "examples" / "ii_v_i_study.ily").read_text(encoding="utf-8")

    s_1_4 = slice_bars(study_src, view_index=0, bar_start=1, bar_end=4, context_padding=1)
    assert s_1_4["section"] == "A"
    assert s_1_4["chords"] == [
        "Bar 1: Dm7",
        "Bar 2: G7",
        "Bar 3: Cmaj7",
        "Bar 4: % (Cmaj7)",
    ]
    assert any("Bar 5:" in item for item in s_1_4["surrounding_bars"]["after"])

    s_9_12 = slice_bars(study_src, view_index=0, bar_start=9, bar_end=12, context_padding=1)
    assert s_9_12["section"] == "B"
    assert "Bar 9: Cm7" in s_9_12["chords"]
    assert "Bar 10: F7" in s_9_12["chords"]
    assert "Bar 11: B♭maj7" in s_9_12["chords"]
    assert any("Bar 8:" in item for item in s_9_12["surrounding_bars"]["before"])
    assert any("Bar 13:" in item for item in s_9_12["surrounding_bars"]["after"])

    v1_1_4 = slice_bars(study_src, view_index=1, bar_start=1, bar_end=4, context_padding=1)
    assert v1_1_4["section"] == "A"
    assert any("F4-A4-C5-E5" in r for r in v1_1_4["rh_voicings_or_melody"])
    assert any("F4-A4-B4-E5" in r for r in v1_1_4["rh_voicings_or_melody"])
    assert "Bar 1: D3" in v1_1_4["lh_bass_or_voicings"]
    assert any("Only C→B" in a for a in v1_1_4["annotations"])

    blues_src = (library_dir / "examples" / "jazz_blues_etude.ily").read_text(encoding="utf-8")
    b_7_8 = slice_bars(blues_src, view_index=0, bar_start=7, bar_end=8, context_padding=0)
    assert b_7_8["chords"] == ["Bar 7: F7", "Bar 8: Am7 D7♭9"]

    gs_src = (library_dir / "examples" / "greensleeves_jazz_waltz.ily").read_text(encoding="utf-8")
    gs_13_16 = slice_bars(gs_src, view_index=0, bar_start=13, bar_end=16, context_padding=0)
    assert gs_13_16["section"] == "A2"
    assert gs_13_16["chords"] == [
        "Bar 13: Am9",
        "Bar 14: B9",
        "Bar 15: Em9",
        "Bar 16: Em6/9",
    ]

    # Synthetic dual-chord-track parenthesized alternates
    dual_src = r"""\version "2.24.0"
\bookpart {
  \header { title = "Dual Track Test" tagline = ##f }
  \score {
    <<
      \new ChordNames \with { fontSize = #-2 } \chordmode {
        \parenthesize cis1:dim7 | \parenthesize d1:m7 |
        s1 | s1 | s1 | s1 | s1 | s1 | s1 | s1 |
        s1 | s1 | s1 | s1 | s1 | s1 | s1 | s1 |
        s1 | s1 | s1 | s1 | s1 | s1 | s1 | s1 |
      }
      \new ChordNames \chordmode {
        d1:m7 | g1:7 |
      }
      \new Staff { \clef treble \time 4/4 d'1 | g'1 \bar "|." }
    >>
  }
}
"""
    dual_1_2 = slice_bars(dual_src, view_index=0, bar_start=1, bar_end=2)
    assert any("Bar 1: Dm7" in c and "(C♯°7)" in c for c in dual_1_2["chords"])
    assert any("Bar 2: G7" in c and "(Dm7)" in c for c in dual_1_2["chords"])


def test_regions_routes_and_chat_selection_injection(
    isolated_config: RFBConfig, tmp_path: Path
) -> None:
    if not isolated_config.resolve_lilypond_binary():
        pytest.skip("LilyPond binary not installed")

    cfg = isolated_config.model_copy(deep=True)
    cfg.rfb_root = tmp_path

    app = create_app(cfg)
    client = TestClient(app)

    # 1. Library regions endpoint
    reg_resp = client.get("/api/pieces/examples__ii_v_i_study/regions")
    assert reg_resp.status_code == 200
    _assert_valid_regions_doc(reg_resp.json(), expected_pages=3)

    # 2. MCP generated sheet regions
    gen = render_generated_sheet(
        cfg,
        title="Selection Drill",
        lilypond_body=TEMPLATES["voicing_sheet"],
        event_bus=app.state.event_bus,
    )
    assert gen["ok"] is True
    sheet_id = gen["sheet_id"]
    gen_reg_resp = client.get(f"/api/generated/{sheet_id}/regions")
    assert gen_reg_resp.status_code == 200
    _assert_valid_regions_doc(gen_reg_resp.json(), expected_pages=1)

    # 3. Chat stream injects <selected_score_sections> even when context_mode == "off"
    captured_prompts: list[str] = []

    async def fake_stream() -> AsyncIterator[str]:
        yield "Here is the section analysis."

    def fake_stream_chat(
        *,
        messages: Any,
        system_prompt: str,
        provider_id: Any = None,
        agent: Any = None,
        model: Any = None,
    ):
        captured_prompts.append(system_prompt)
        return "agy", "mock-model", fake_stream()

    app.state.provider_router.stream_chat = fake_stream_chat  # type: ignore[method-assign]

    chat_resp = client.post(
        "/api/chat/stream",
        json={
            "messages": [{"role": "user", "content": "Explain these bars"}],
            "piece_id": "examples__ii_v_i_study",
            "context_mode": "off",
            "selections": [
                {
                    "piece_id": "examples/ii_v_i_study",
                    "generated_sheet_id": None,
                    "view_index": 0,
                    "view_title": "Lead Sheet",
                    "page": 1,
                    "bar_start": 9,
                    "bar_end": 12,
                    "section": "B",
                    "bbox": [0.07, 0.37, 0.86, 0.07],
                },
                {
                    "piece_id": None,
                    "generated_sheet_id": sheet_id,
                    "view_index": 0,
                    "view_title": "Selection Drill",
                    "page": 1,
                    "bar_start": 1,
                    "bar_end": 2,
                    "section": "A",
                    "bbox": [0.1, 0.1, 0.4, 0.1],
                },
            ],
        },
    )
    assert chat_resp.status_code == 200
    assert len(captured_prompts) == 1
    prompt = captured_prompts[0]
    assert "<selected_score_sections>" in prompt
    assert "</selected_score_sections>" in prompt
    assert "Bar 9: Cm7" in prompt
    assert "Bar 10: F7" in prompt
    assert "Selection Drill" in prompt
