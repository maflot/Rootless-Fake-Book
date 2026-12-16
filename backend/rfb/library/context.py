"""Harmonic context and jazz-piano tutor prompt construction."""

from __future__ import annotations

from typing import Literal

from rfb.config import RFBConfig
from rfb.library.catalog import CatalogRecord, LibraryCatalog
from rfb.models import ScoreSelection, ViewInfo
from rfb.parser.lilypond import slice_bars

__all__ = [
    "build_generated_sheet_context",
    "build_musical_context",
    "build_selections_context",
    "build_tutor_system_prompt",
]


def build_tutor_system_prompt(response_style: str = "brief") -> str:
    """Delegate to ``rfb.llm.prompts.build_tutor_system_prompt`` without import cycles."""
    from rfb.llm.prompts import build_tutor_system_prompt as _impl

    return _impl(response_style=response_style)


def _format_chord_view(view: ViewInfo) -> list[str]:
    lines: list[str] = []
    for track in view.chord_tracks:
        lines.append(f"  [{track.label}]")
        for sec in track.sections:
            sec_name = sec.get("section", "Section")
            bars = sec.get("bars", [])
            lines.append(f"    {sec_name}: | " + " | ".join(bars) + " |")
    return lines


def build_musical_context(
    record: CatalogRecord,
    mode: Literal["off", "chords", "full"],
    active_view_index: int | None = None,
) -> str:
    """Build opt-in musical context for the AI tutor according to ``mode``."""
    if mode == "off" or record.parsed is None:
        return ""

    parsed = record.parsed
    lines: list[str] = [
        f"Piece: {parsed.title}",
    ]
    if parsed.subtitle:
        lines.append(f"Subtitle: {parsed.subtitle}")
    if parsed.composer:
        lines.append(f"Composer: {parsed.composer}")
    meta_parts = []
    if parsed.key:
        meta_parts.append(f"Key: {parsed.key}")
    if parsed.time_signature:
        meta_parts.append(f"Time: {parsed.time_signature}")
    if parsed.tempo:
        meta_parts.append(f"Tempo: {parsed.tempo}")
    if meta_parts:
        lines.append(" | ".join(meta_parts))

    if mode == "chords":
        # Prefer View 0 lead sheet chords, plus active view chords if distinct (e.g. reharm view).
        if parsed.views:
            lead = parsed.views[0]
            if lead.rehearsal_marks:
                lines.append(f"Rehearsal Marks: {', '.join(lead.rehearsal_marks)}")
            if lead.chord_tracks:
                lines.append(f"Chord Progression ({lead.short_title}):")
                lines.extend(_format_chord_view(lead))

            if (
                active_view_index is not None
                and 0 < active_view_index < len(parsed.views)
                and parsed.views[active_view_index].chord_tracks
            ):
                active_v = parsed.views[active_view_index]
                lines.append(f"Active Companion View Chords ({active_v.short_title}):")
                lines.extend(_format_chord_view(active_v))
        return "\n".join(lines)

    # mode == "full"
    lines.append("")
    lines.append(f"Views ({len(parsed.views)}):")
    for v in parsed.views:
        marker = " [ACTIVE VIEW]" if active_view_index == v.index else ""
        lines.append(f"\n=== View {v.index + 1}: {v.title}{marker} ===")
        if v.subtitle:
            lines.append(f"Subtitle: {v.subtitle}")
        if v.rehearsal_marks:
            lines.append(f"Sections/Marks: {', '.join(v.rehearsal_marks)}")
        if v.chord_tracks:
            lines.append("Chords:")
            lines.extend(_format_chord_view(v))
        if v.voicings:
            lines.append("Notated Voicings (bottom -> top) & Cues:")
            cur_sec = None
            row_items: list[str] = []
            for vm in v.voicings:
                if vm.section != cur_sec:
                    if row_items:
                        lines.append(f"  [{cur_sec or 'Main'}] " + " | ".join(row_items))
                        row_items = []
                    cur_sec = vm.section
                entry = f"{vm.notes} ({vm.cue})" if vm.cue else vm.notes
                row_items.append(entry)
            if row_items:
                lines.append(f"  [{cur_sec or 'Main'}] " + " | ".join(row_items))
        if v.practice_notes:
            lines.append("Practice Notes:")
            for note in v.practice_notes:
                lines.append(f"  - {note}")

    if record.annotation_text:
        lines.append("\n=== Practice Guide & Harmonic Analysis (.tex) ===")
        lines.append(record.annotation_text)

    return "\n".join(lines)


def build_selections_context(
    selections: list[ScoreSelection],
    catalog: LibraryCatalog,
    config: RFBConfig,
) -> str:
    """Build `<selected_score_sections>` prompt context from explicit bar/region picks."""
    if not selections:
        return ""

    blocks: list[str] = ["<selected_score_sections>"]
    for idx, sel in enumerate(selections, start=1):
        ily_source: str | None = None
        source_title = ""

        if sel.generated_sheet_id:
            from rfb.mcp_server.sheets import get_generated_sheet

            info = get_generated_sheet(config, sel.generated_sheet_id)
            if info is not None:
                source_title = info.title
                ily_path = (config.generated_dir / info.sheet_id / "sheet.ily").resolve()
                if ily_path.is_relative_to(config.generated_dir) and ily_path.is_file():
                    ily_source = ily_path.read_text(encoding="utf-8")
        elif sel.piece_id:
            rec = catalog.get_record(sel.piece_id)
            if rec is not None:
                source_title = rec.summary.title
                if rec.summary.source_type == "lilypond" and rec.source_path.is_file():
                    ily_source = rec.source_path.read_text(encoding="utf-8")

        header_bits = [f"Selection {idx}"]
        if source_title:
            header_bits.append(source_title)
        elif sel.label:
            header_bits.append(sel.label)
        if sel.view_title:
            header_bits.append(sel.view_title)
        if sel.section:
            header_bits.append(f"Section {sel.section}")
        if sel.bar_start is not None:
            b_end = sel.bar_end if sel.bar_end is not None else sel.bar_start
            header_bits.append(f"Bar {sel.bar_start}" if sel.bar_start == b_end else f"Bars {sel.bar_start}-{b_end}")
        elif sel.page:
            header_bits.append(f"Page {sel.page}")

        lines: list[str] = ["--- " + " | ".join(header_bits) + " ---"]

        if ily_source and sel.bar_start is not None:
            b_end = sel.bar_end if sel.bar_end is not None else sel.bar_start
            sliced = slice_bars(
                ily_source,
                view_index=sel.view_index,
                bar_start=sel.bar_start,
                bar_end=b_end,
                context_padding=1,
            )
            meta = []
            if sliced.get("key"):
                meta.append(f"Key: {sliced['key']}")
            if sliced.get("time_signature"):
                meta.append(f"Time: {sliced['time_signature']}")
            if meta:
                lines.append(" | ".join(meta))
            if sliced.get("chords"):
                lines.append("Chords: " + " | ".join(sliced["chords"]))
            if sliced.get("rh_voicings_or_melody"):
                lines.append("RH / Melody: " + " | ".join(sliced["rh_voicings_or_melody"]))
            if sliced.get("lh_bass_or_voicings"):
                lines.append("LH / Bass: " + " | ".join(sliced["lh_bass_or_voicings"]))
            if sliced.get("annotations"):
                lines.append("Annotations: " + "; ".join(sliced["annotations"]))
            sur = sliced.get("surrounding_bars", {})
            if sur.get("before"):
                lines.append("Context before: " + " ; ".join(sur["before"]))
            if sur.get("after"):
                lines.append("Context after: " + " ; ".join(sur["after"]))
        else:
            if sel.label:
                lines.append(f"Label: {sel.label}")
            if sel.bbox and len(sel.bbox) == 4:
                lines.append(
                    f"Page {sel.page} region bbox (normalized x,y,w,h): "
                    f"[{', '.join(f'{v:.3f}' for v in sel.bbox)}]"
                )

        blocks.append("\n".join(lines))

    blocks.append("</selected_score_sections>")
    return "\n\n".join(blocks)


def build_generated_sheet_context(sheet_id: str, config: RFBConfig) -> str:
    """Attach the active generated/imported ``.ily`` source so Tutor can call ``patch_sheet``."""
    from rfb.mcp_server.sheets import get_generated_sheet

    info = get_generated_sheet(config, sheet_id)
    if info is None:
        return ""
    ily_path = (config.generated_dir / info.sheet_id / "sheet.ily").resolve()
    if not ily_path.is_relative_to(config.generated_dir) or not ily_path.is_file():
        return ""
    raw_ily = ily_path.read_text(encoding="utf-8")
    return (
        f'<active_generated_sheet sheet_id="{info.sheet_id}" title="{info.title}" '
        f'chapter="{info.chapter}" version="{info.version}">\n'
        f"When editing or fixing bars in this sheet, call `patch_sheet` with `sheet_id=\"{info.sheet_id}\"`.\n"
        f"```lilypond\n{raw_ily.strip()}\n```\n"
        "</active_generated_sheet>"
    )
