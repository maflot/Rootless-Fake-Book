"""Tests for opt-in musical context injection and tutor system prompts."""

from __future__ import annotations

from pathlib import Path

from rfb.config import RFBConfig
from rfb.library.catalog import LibraryCatalog
from rfb.library.context import build_musical_context, build_tutor_system_prompt


def test_context_modes_off_chords_full(isolated_config: RFBConfig, tmp_path: Path) -> None:
    # Attach a synthetic annotation to verify .tex guide injection in full mode
    ann_dir = Path(isolated_config.library.root) / "annotations"
    ann_dir.mkdir(exist_ok=True)
    ann_path = ann_dir / "ii_v_i_study.tex"
    ann_path.write_text(
        r"\textbf{Harmonic Cue:} Voice-lead the 7th down a half step on every ii--V.",
        encoding="utf-8",
    )
    try:
        catalog = LibraryCatalog(isolated_config)
        study = catalog.get_record("examples__ii_v_i_study")
        assert study is not None

        assert build_musical_context(study, mode="off") == ""

        chords_ctx = build_musical_context(study, mode="chords")
        assert "Piece: ii–V–I Study" in chords_ctx
        assert "Key: C Major" in chords_ctx
        assert "Dm7" in chords_ctx
        assert "Notated Voicings" not in chords_ctx
        assert "Voice-lead the 7th down a half step" not in chords_ctx

        full_ctx = build_musical_context(study, mode="full", active_view_index=1)
        assert "[ACTIVE VIEW]" in full_ctx
        assert "Notated Voicings" in full_ctx
        assert "F4-A4-C5-E5" in full_ctx
        assert "Practice Guide & Harmonic Analysis (.tex)" in full_ctx
        assert "Voice-lead the 7th down a half step" in full_ctx
    finally:
        ann_path.unlink(missing_ok=True)


def test_tutor_system_prompt_styles() -> None:
    brief = build_tutor_system_prompt()
    detailed = build_tutor_system_prompt("detailed")
    spoken = build_tutor_system_prompt("spoken")

    assert "RESPONSE STYLE: brief" in brief
    assert "5–8 lines max" in brief
    assert "No filler openings" in brief
    assert "patch_sheet" in brief

    assert "RESPONSE STYLE: detailed" in detailed
    assert "Type A/B rootless voicings" in detailed

    assert "RESPONSE STYLE: spoken" in spoken
    assert "2 to 3 plain, conversational sentences" in spoken

    # Legacy identifiers normalize seamlessly
    assert build_tutor_system_prompt("standard") == detailed
    assert build_tutor_system_prompt("concise_spoken") == spoken
