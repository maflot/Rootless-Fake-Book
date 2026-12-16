"""Post-process LilyPond Scheme region geometry (and SVG fallback) into regions.json."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from rfb.parser.lilypond import extract_bookpart_bar_chords

_VIEWBOX_RE = re.compile(r'viewBox="([^"]+)"')
_PATH_MAT_RE = re.compile(
    r'<path[^>]*\bd="([^"]+)"[^>]*\btransform="matrix\(([^)]+)\)"'
)
_PATH_PLAIN_RE = re.compile(r'<path[^>]*\bd="([^"]+)"(?![^>]*transform=)')
_MOVE_LINE_RE = re.compile(r"([ML])\s*([-\d.]+)\s+([-\d.]+)")

_OPENING_ONLY_GLYPHS = {".|:", "[|:", "[|"}


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _round_bbox(x0: float, y0: float, x1: float, y1: float) -> list[float]:
    cx0 = round(_clamp01(x0), 5)
    cy0 = round(_clamp01(y0), 5)
    cx1 = round(max(cx0 + 0.001, _clamp01(x1)), 5)
    cy1 = round(max(cy0 + 0.001, _clamp01(y1)), 5)
    return [cx0, cy0, round(cx1 - cx0, 5), round(cy1 - cy0, 5)]


def _view_index_for_page(page_num: int, raw_bp: int | None, bookpart_pages: list[list[int]] | None) -> int:
    if bookpart_pages:
        for idx, pages in enumerate(bookpart_pages):
            if page_num in pages:
                return idx
    if raw_bp is not None and raw_bp >= 1:
        return raw_bp - 1
    return 0


def _dedup_barlines(raw_barlines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse stacked PianoStaff barlines at identical X positions into one entry."""
    sorted_bls = sorted(raw_barlines, key=lambda b: (float(b.get("x0", 0.0)), float(b.get("x1", 0.0))))
    merged: list[dict[str, Any]] = []
    for bl in sorted_bls:
        x0 = _clamp01(float(bl.get("x0", 0.0)))
        x1 = max(x0, _clamp01(float(bl.get("x1", x0))))
        bar = int(bl.get("bar", -1))
        mpos = float(bl.get("mpos", 0.0))
        glyph = str(bl.get("glyph", "|"))
        if merged and abs(x0 - merged[-1]["x0"]) <= 0.0045:
            prev = merged[-1]
            prev["x0"] = min(prev["x0"], x0)
            prev["x1"] = max(prev["x1"], x1)
            if prev["bar"] < 0 <= bar:
                prev["bar"] = bar
            if glyph not in ("|", "") and prev["glyph"] in ("|", ""):
                prev["glyph"] = glyph
        else:
            merged.append(
                {"x0": x0, "x1": x1, "bar": bar, "mpos": mpos, "glyph": glyph}
            )
    return merged


def _build_system_bars(
    raw_sys: dict[str, Any],
    *,
    sys_bbox: list[float],
    current_section: str,
    chords_by_bar: dict[int, str],
) -> tuple[dict[str, Any], str]:
    """Convert one system's barlines + rehearsal marks into contiguous bar boxes."""
    sx, sy, sw, sh = sys_bbox
    sx1 = sx + sw
    msx = max(sx, min(_clamp01(float(raw_sys.get("music_start_x", sx))), sx1 - 0.01))
    first_bar = int(raw_sys.get("first_bar", 1))
    first_mpos = float(raw_sys.get("first_mpos", 0.0))

    marks = sorted(
        (
            {"x": float(m.get("x", sx)), "text": str(m.get("text", "")).strip()}
            for m in raw_sys.get("marks", [])
            if str(m.get("text", "")).strip()
        ),
        key=lambda m: m["x"],
    )
    barlines = _dedup_barlines(raw_sys.get("barlines", []))

    cursor_x = msx
    bar_idx_start = 0
    if barlines:
        first_bl = barlines[0]
        if (
            first_mpos >= -1e-4
            and abs(first_bl["x0"] - cursor_x) <= 0.03
            and (first_bl["bar"] <= first_bar or first_bl["glyph"] in _OPENING_ONLY_GLYPHS)
        ):
            cursor_x = max(cursor_x, first_bl["x1"])
            bar_idx_start = 1

    # Opening section before or near first bar
    mark_ptr = 0
    sys_opening_section = current_section
    while mark_ptr < len(marks) and marks[mark_ptr]["x"] <= cursor_x + 0.025:
        current_section = marks[mark_ptr]["text"]
        sys_opening_section = current_section
        mark_ptr += 1

    bars: list[dict[str, Any]] = []
    running_bar = 0 if first_mpos < -1e-4 else first_bar
    prev_assigned: int | None = None

    remaining_bls = barlines[bar_idx_start:]
    for idx, bl in enumerate(remaining_bls):
        is_last = idx == len(remaining_bls) - 1
        bl_mid = (bl["x0"] + bl["x1"]) * 0.5
        right_x = max(bl_mid, bl["x1"]) if is_last else bl_mid
        if right_x <= cursor_x + 0.004:
            cursor_x = max(cursor_x, right_x)
            continue

        # Advance marks belonging to the start of this bar
        while mark_ptr < len(marks) and marks[mark_ptr]["x"] <= cursor_x + 0.025:
            current_section = marks[mark_ptr]["text"]
            mark_ptr += 1

        # Determine 1-based bar number (0 for pickup)
        bl_bar = bl["bar"]
        if len(bars) == 0 and first_mpos < -1e-4:
            bar_num = 0
        elif bl_bar > 0:
            candidate = bl_bar - 1
            if prev_assigned is not None and candidate <= prev_assigned:
                bar_num = prev_assigned + 1
            else:
                bar_num = candidate
        else:
            bar_num = running_bar if prev_assigned is None else prev_assigned + 1

        prev_assigned = bar_num
        running_bar = bar_num + 1

        bx0 = round(cursor_x, 5)
        bw = round(max(0.002, min(sx1, right_x) - bx0), 5)
        bars.append(
            {
                "bar": bar_num,
                "section": current_section,
                "chords": chords_by_bar.get(bar_num, ""),
                "bbox": [bx0, sy, bw, sh],
            }
        )
        cursor_x = bx0 + bw

    # If the system has trailing content after its last barline or no barlines at all
    if not bars:
        while mark_ptr < len(marks):
            current_section = marks[mark_ptr]["text"]
            mark_ptr += 1
        bars.append(
            {
                "bar": running_bar,
                "section": current_section,
                "chords": chords_by_bar.get(running_bar, ""),
                "bbox": [round(cursor_x, 5), sy, round(max(0.01, sx1 - cursor_x), 5), sh],
            }
        )

    # Consume any remaining marks anchored later on this system
    while mark_ptr < len(marks):
        current_section = marks[mark_ptr]["text"]
        mark_ptr += 1

    # Prefer a mark label introduced at Bar 1 when Bar 0 was just a pickup
    if not sys_opening_section and marks:
        sys_opening_section = marks[0]["text"]
    elif not sys_opening_section and bars:
        sys_opening_section = bars[0]["section"]

    sys_dict = {
        "index": 0,
        "section": sys_opening_section,
        "has_mark": bool(marks),
        "bbox": sys_bbox,
        "bars": bars,
    }
    return sys_dict, current_section


def _resolve_vertical_overlaps(systems: list[dict[str, Any]]) -> None:
    """Sort systems top-to-bottom and clamp adjacent Y bounds so they never overlap."""
    systems.sort(key=lambda s: s["bbox"][1])
    for idx, sys_obj in enumerate(systems):
        sys_obj["index"] = idx
        if idx == 0:
            continue
        prev = systems[idx - 1]
        py0, ph = prev["bbox"][1], prev["bbox"][3]
        cy0, ch = sys_obj["bbox"][1], sys_obj["bbox"][3]
        py1 = py0 + ph
        cy1 = cy0 + ch
        if py1 > cy0:
            mid = round((py1 + cy0) * 0.5, 5)
            new_ph = round(max(0.005, mid - py0), 5)
            new_ch = round(max(0.005, cy1 - mid), 5)
            prev["bbox"][3] = new_ph
            for b in prev["bars"]:
                b["bbox"][3] = new_ph
            sys_obj["bbox"][1] = round(py0 + new_ph, 5)
            sys_obj["bbox"][3] = new_ch
            for b in sys_obj["bars"]:
                b["bbox"][1] = sys_obj["bbox"][1]
                b["bbox"][3] = new_ch


def _extract_svg_fallback_page(
    svg_path: Path, page_num: int, view_index: int
) -> dict[str, Any]:
    """Best-effort Cairo-SVG fallback detecting horizontal staff groups & vertical barlines."""
    if not svg_path.is_file():
        return {"page": page_num, "view_index": view_index, "systems": []}

    svg = svg_path.read_text(encoding="utf-8", errors="ignore")
    vb_m = _VIEWBOX_RE.search(svg)
    if not vb_m:
        return {"page": page_num, "view_index": view_index, "systems": []}
    vb_parts = [float(v) for v in vb_m.group(1).split()]
    if len(vb_parts) != 4 or vb_parts[2] <= 0 or vb_parts[3] <= 0:
        return {"page": page_num, "view_index": view_index, "systems": []}
    pw, ph = vb_parts[2], vb_parts[3]

    staff_lines: list[tuple[float, float, float]] = []
    vert_lines: list[tuple[float, float, float]] = []

    def inspect_segment(x1: float, y1: float, x2: float, y2: float) -> None:
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        if dx > pw * 0.45 and dy < 1.5:
            staff_lines.append((min(x1, x2) / pw, max(x1, x2) / pw, ((y1 + y2) * 0.5) / ph))
        elif dx < 1.2 and ph * 0.015 < dy < ph * 0.16:
            vert_lines.append((min(x1, x2) / pw, min(y1, y2) / ph, max(y1, y2) / ph))

    for m in _PATH_MAT_RE.finditer(svg):
        pts = _MOVE_LINE_RE.findall(m.group(1))
        if len(pts) != 2:
            continue
        nums = [float(x) for x in m.group(2).split(",")]
        if len(nums) != 6:
            continue
        a, b, c, d_, e, f = nums
        x1, y1 = float(pts[0][1]), float(pts[0][2])
        x2, y2 = float(pts[1][1]), float(pts[1][2])
        inspect_segment(a * x1 + c * y1 + e, b * x1 + d_ * y1 + f, a * x2 + c * y2 + e, b * x2 + d_ * y2 + f)

    for m in _PATH_PLAIN_RE.finditer(svg):
        pts = _MOVE_LINE_RE.findall(m.group(1))
        if len(pts) != 2:
            continue
        inspect_segment(float(pts[0][1]), float(pts[0][2]), float(pts[1][1]), float(pts[1][2]))

    if not staff_lines:
        return {"page": page_num, "view_index": view_index, "systems": []}

    # Group staff lines into systems separated by vertical gaps > 0.03 * page height
    staff_lines.sort(key=lambda t: t[2])
    groups: list[list[tuple[float, float, float]]] = [[staff_lines[0]]]
    for seg in staff_lines[1:]:
        if seg[2] - groups[-1][-1][2] > 0.03:
            groups.append([seg])
        else:
            groups[-1].append(seg)

    systems: list[dict[str, Any]] = []
    running_bar = 1
    for idx, grp in enumerate(groups):
        sx0 = min(t[0] for t in grp)
        sx1 = max(t[1] for t in grp)
        sy0 = max(0.0, grp[0][2] - 0.028)
        sy1 = min(1.0, grp[-1][2] + 0.018)
        bbox = _round_bbox(sx0, sy0, sx1, sy1)

        # Match vertical barline strokes crossing this system
        xs = sorted(
            vx
            for vx, vy0, vy1 in vert_lines
            if sx0 - 0.005 <= vx <= sx1 + 0.005 and vy1 >= sy0 and vy0 <= sy1
        )
        dedup_xs: list[float] = []
        for vx in xs:
            if not dedup_xs or vx - dedup_xs[-1] > 0.015:
                dedup_xs.append(vx)

        bars: list[dict[str, Any]] = []
        if len(dedup_xs) >= 2:
            for b_i in range(len(dedup_xs) - 1):
                bx0 = round(dedup_xs[b_i], 5)
                bx1 = round(dedup_xs[b_i + 1], 5)
                if bx1 - bx0 < 0.02:
                    continue
                bars.append(
                    {
                        "bar": running_bar,
                        "section": "",
                        "chords": "",
                        "bbox": [bx0, bbox[1], round(bx1 - bx0, 5), bbox[3]],
                    }
                )
                running_bar += 1
        else:
            bars.append(
                {
                    "bar": running_bar,
                    "section": "",
                    "chords": "",
                    "bbox": bbox,
                }
            )
            running_bar += 1

        systems.append(
            {
                "index": idx,
                "section": "",
                "has_mark": False,
                "bbox": bbox,
                "bars": bars,
            }
        )

    _resolve_vertical_overlaps(systems)
    return {"page": page_num, "view_index": view_index, "systems": systems}


def build_regions_document(
    raw_jsonl_path: Path | None,
    svg_paths: list[Path],
    *,
    ily_source: str | None = None,
    bookpart_pages: list[list[int]] | None = None,
) -> dict[str, Any]:
    """Assemble normalized ``regions.json`` payload across all compiled pages."""
    raw_pages_by_num: dict[int, dict[str, Any]] = {}
    if raw_jsonl_path is not None and raw_jsonl_path.is_file():
        for line in raw_jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
                pnum = int(entry["page"])
                raw_pages_by_num[pnum] = entry
            except (ValueError, KeyError, json.JSONDecodeError):
                continue

    chord_cache: dict[int, dict[int, str]] = {}
    bp_section: dict[int, str] = {}
    pages_out: list[dict[str, Any]] = []

    total_pages = max(len(svg_paths), max(raw_pages_by_num.keys(), default=0))
    for page_num in range(1, total_pages + 1):
        raw_page = raw_pages_by_num.get(page_num)
        raw_bp = int(raw_page.get("bookpart", 1)) if raw_page else None
        view_index = _view_index_for_page(page_num, raw_bp, bookpart_pages)
        svg_path = svg_paths[page_num - 1] if page_num - 1 < len(svg_paths) else Path("")

        if ily_source and view_index not in chord_cache:
            chord_cache[view_index] = extract_bookpart_bar_chords(ily_source, view_index)
        chords_by_bar = chord_cache.get(view_index, {})

        systems_out: list[dict[str, Any]] = []
        if raw_page and raw_page.get("systems"):
            cur_sec = bp_section.get(view_index, "")
            for raw_sys in raw_page["systems"]:
                rb = raw_sys.get("bbox", [0.07, 0.1, 0.86, 0.1])
                sys_bbox = _round_bbox(
                    float(rb[0]),
                    float(rb[1]),
                    float(rb[0]) + float(rb[2]),
                    float(rb[1]) + float(rb[3]),
                )
                sys_dict, cur_sec = _build_system_bars(
                    raw_sys,
                    sys_bbox=sys_bbox,
                    current_section=cur_sec,
                    chords_by_bar=chords_by_bar,
                )
                systems_out.append(sys_dict)
            bp_section[view_index] = cur_sec
            _resolve_vertical_overlaps(systems_out)
        elif svg_path.is_file():
            fallback_page = _extract_svg_fallback_page(svg_path, page_num, view_index)
            systems_out = fallback_page["systems"]

        pages_out.append(
            {
                "page": page_num,
                "view_index": view_index,
                "systems": systems_out,
            }
        )

    return {"pages": pages_out}
