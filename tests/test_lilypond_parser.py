"""Tests for the LilyPond .ily and LaTeX .tex parsers using demo charts and synthetic fixtures."""

from __future__ import annotations

from pathlib import Path

from rfb.parser.lilypond import parse_lilypond_file, parse_tex_annotation


def test_parse_ii_v_i_study_multi_bookpart_and_voicings(library_dir: Path) -> None:
    parsed = parse_lilypond_file(library_dir / "examples" / "ii_v_i_study.ily", is_song=True)
    assert parsed.title == "ii–V–I Study"
    assert parsed.composer == "RFB Demo"
    assert parsed.key == "C Major"
    assert parsed.time_signature == "4/4"
    assert "Medium Swing" in parsed.tempo

    assert len(parsed.views) == 3
    assert [v.short_title for v in parsed.views] == [
        "Lead Sheet",
        "Voicing & Practice Sheet",
        "4-Inversion Cycle Drill",
    ]

    lead = parsed.views[0]
    assert lead.rehearsal_marks == ["A", "B"]
    assert len(lead.chord_tracks) == 1
    first_bars = lead.chord_tracks[0].sections[0]["bars"]
    assert first_bars[0] == "Dm7"
    assert first_bars[1] == "G7"
    assert first_bars[2] == "Cmaj7"

    voicing_sheet = parsed.views[1]
    assert len(voicing_sheet.voicings) >= 16
    assert voicing_sheet.voicings[0].notes == "F4-A4-C5-E5"
    assert voicing_sheet.voicings[0].cue == "A: 3-5-7-9"
    assert any("Guide-Tone Lock" in n for n in voicing_sheet.practice_notes)


def test_parse_jazz_blues_etude_shells_and_sections(library_dir: Path) -> None:
    parsed = parse_lilypond_file(library_dir / "examples" / "jazz_blues_etude.ily", is_song=True)
    assert parsed.title == "F Jazz Blues Étude"
    assert parsed.key == "F Major"
    assert parsed.time_signature == "4/4"
    assert len(parsed.views) == 2
    assert parsed.views[0].rehearsal_marks == ["A", "B", "C"]

    comping = parsed.views[1]
    assert comping.short_title == "LH Shells & Rootless Comping"
    assert any(v.notes == "E♭4-G4-A4-D5" for v in comping.voicings)
    assert any(v.notes == "F2-E♭3" for v in comping.voicings)
    assert any("Turnaround" in n for n in comping.practice_notes)


def test_parse_dual_chord_tracks_slash_altered_meters_and_tex(
    library_dir: Path, tmp_path: Path
) -> None:
    # Template annotation parses cleanly
    tmpl_tex = parse_tex_annotation(library_dir / "annotations" / "_template.tex")
    assert "Standard tonic voicing" in tmpl_tex

    # Custom synthetic annotation parses musical symbols
    ann_path = tmp_path / "etude.tex"
    ann_path.write_text(
        r"""\begin{tabularx}{\textwidth}{@{}l l l X@{}}
  1--4 & C7\sharp9\sharp5 & C--E--G\sharp--B\flat--D\sharp & Dominant altered color \\
  5--8 & Am7/D & D bass & Sus turnaround \to tonic \\
\end{tabularx}""",
        encoding="utf-8",
    )
    parsed_tex = parse_tex_annotation(ann_path)
    assert "♯" in parsed_tex
    assert "♭" in parsed_tex
    assert "→" in parsed_tex

    # Synthetic multi-meter & dual-chord-track LilyPond fixture
    synth_ily = tmp_path / "synth_chart.ily"
    synth_ily.write_text(
        r"""\version "2.24.0"
\bookpart {
  \header { title = "Synthetic Waltz & Meter Study" tagline = ##f }
  \score {
    <<
      \new ChordNames \with { fontSize = #-2 } \chordmode {
        \parenthesize e2.:m7 | \parenthesize a2.:7.9+.5+ |
        s2. | s2. | s2. | s2. | s2. | s2. |
        s2. | s2. | s2. | s2. | s2. | s2. |
        s2. | s2. | s2. | s2. | s2. | s2. |
      }
      \new ChordNames \chordmode {
        a2.:m7/d | s2. | \bar "|."
      }
      \new Staff \relative c' {
        \clef treble
        \key e \minor
        \time 3/4
        \tempo "Jazz Waltz" 4 = 160
        \rbMark "A"
        e2. | fis2. | \rbMark "B" g2. | \rbMark "C" b2. \bar "|."
      }
    >>
  }
}
\bookpart {
  \header { title = "Synthetic Study — Two-Page Drill" tagline = ##f }
  \score {
    <<
      \new ChordNames \chordmode { d1:m7 | g1:7 | }
      \new Staff { \clef bass \time 4/4 <d f>1 | \pageBreak <g, f>1 \bar "|." }
    >>
  }
}
""",
        encoding="utf-8",
    )
    parsed = parse_lilypond_file(synth_ily, is_song=True)
    assert parsed.key == "E Minor"
    assert parsed.time_signature == "3/4"
    assert parsed.tempo == "Jazz Waltz (♩ = 160)"
    assert len(parsed.views) == 2
    assert parsed.views[0].rehearsal_marks == ["A", "B", "C"]
    assert len(parsed.views[0].chord_tracks) == 2
    assert parsed.views[0].chord_tracks[0].is_alternate is True
    assert parsed.views[0].chord_tracks[1].is_alternate is False
    alt_bars = parsed.views[0].chord_tracks[0].sections[0]["bars"]
    assert any("A7♯9♯5" in b for b in alt_bars)
    main_bars = parsed.views[0].chord_tracks[1].sections[0]["bars"]
    assert "Am7/D" in main_bars
    assert "%" in main_bars
    assert parsed.views[1].estimated_pages == 2
    assert parsed.views[1].voicings[0].notes == "D3-F3"


def test_parse_greensleeves_public_domain_showcase(library_dir: Path) -> None:
    ily = library_dir / "examples" / "greensleeves_jazz_waltz.ily"
    header_top = ily.read_text(encoding="utf-8")[:400]
    assert "Public Domain" in header_top
    assert "CC0" in header_top

    parsed = parse_lilypond_file(ily, is_song=True)
    assert parsed.title == "Greensleeves"
    assert "Public Domain" in parsed.composer
    assert parsed.key == "E Minor"
    assert parsed.time_signature == "3/4"
    assert [v.short_title for v in parsed.views] == [
        "Lead Sheet",
        "Voicing & Practice Sheet",
        "4-Inversion Cycle Drill",
    ]
    assert parsed.views[0].rehearsal_marks == ["A1", "A2", "B1", "B2"]
    assert len(parsed.views[1].voicings) >= 32
    assert any("Bars 13–16 Cadence" in n for n in parsed.views[1].practice_notes)
