"""LilyPond sheet compilation, scratch storage, and safe library persistence."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from rfb.config import RFBConfig
from rfb.events import EventBus
from rfb.library.catalog import LibraryCatalog
from rfb.models import GeneratedSheetInfo
from rfb.renderer.regions import build_regions_document

_NOISE_PATTERNS = (
    "GNU LilyPond",
    "Copyright (c)",
    "Han-Wen Nienhuys",
    "Jan Nieuwenhuizen",
    "Aktuelles Verzeichnis",
    "Changing working directory",
    "wird verarbeitet",
    "Processing ",
    "Analysieren...",
    "Parsing...",
    "Interpretation der Musik",
    "Interpreting music",
    "Vorverarbeitung der grafischen",
    "Preprocessing graphical",
    "Ideale Seitenanzahl",
    "Finding the ideal",
    "Musik wird auf",
    "Fitting music",
    "Systeme erstellen",
    "Drawing systems",
    "Layout output to",
    "Success: compilation",
    "RFB_BOOKPART_PAGES:",
    "rfb region extractor skipped",
)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_SAFE_CHAPTER_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*(?:\.ily)?$")


def _slugify(text: str, default: str = "sheet") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:40] or default


def _ly_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def wrap_lilypond_body(title: str, lilypond_body: str, subtitle: str = "") -> str:
    """Wrap raw LilyPond markup/score/bookpart input into a valid standalone ``.ily``."""
    cleaned = re.sub(
        r'^\s*\\include\s+"[^"]*style/[^"]*"\s*$',
        "",
        lilypond_body.strip(),
        flags=re.MULTILINE,
    ).strip()

    has_version = bool(re.search(r"\\version\s+\"[^\"]+\"", cleaned))
    version_line = '\\version "2.24.0"\n\n' if not has_version else ""

    header_lines = [f'    title = "{_ly_escape(title)}"']
    if subtitle.strip():
        header_lines.append(f'    subtitle = "{_ly_escape(subtitle.strip())}"')
    header_lines.append("    tagline = ##f")
    header_block = "  \\header {\n" + "\n".join(header_lines) + "\n  }"

    if re.search(r"\\bookpart\b", cleaned):
        if not re.search(r"\\header\s*\{", cleaned):
            cleaned = re.sub(
                r"(\\bookpart\s*\{)",
                lambda m: f"{m.group(1)}\n{header_block}\n",
                cleaned,
                count=1,
            )
        return f"{version_line}{cleaned}\n"

    if re.search(r"\\score\b", cleaned):
        return (
            f'\\version "2.24.0"\n\n'
            f"\\bookpart {{\n"
            f"{header_block}\n\n"
            f"{cleaned}\n"
            f"}}\n"
        )

    return (
        f'\\version "2.24.0"\n\n'
        f"\\bookpart {{\n"
        f"{header_block}\n\n"
        f"  \\score {{\n"
        f"{cleaned}\n"
        f"  }}\n"
        f"}}\n"
    )


_BARCHECK_RE = re.compile(
    r"(?:bar\s*check\s+failed|barcheck\s+failed|takt(?:über|ueber)?prüfung)",
    re.IGNORECASE,
)


def extract_barcheck_warnings(log: str, tmp_dir: Path | None = None) -> list[str]:
    """Extract LilyPond bar-check warnings with source line context."""
    cleaned = log
    if tmp_dir is not None:
        cleaned = cleaned.replace(str(tmp_dir) + "/", "")
        cleaned = cleaned.replace(str(tmp_dir), "")

    lines = cleaned.splitlines()
    warnings: list[str] = []
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        if _BARCHECK_RE.search(raw):
            snippet = [lines[i].rstrip()]
            if i + 1 < len(lines) and lines[i + 1].strip():
                snippet.append(lines[i + 1].rstrip())
                if i + 2 < len(lines) and "|" in lines[i + 2]:
                    snippet.append(lines[i + 2].rstrip())
            warnings.append("\n".join(snippet))
        i += 1
    return warnings


def clean_lilypond_errors(log: str, tmp_dir: Path | None = None) -> str:
    """Strip progress noise and internal temp paths from LilyPond stderr/stdout."""
    cleaned = log
    if tmp_dir is not None:
        cleaned = cleaned.replace(str(tmp_dir) + "/", "")
        cleaned = cleaned.replace(str(tmp_dir), "")

    kept: list[str] = []
    for raw in cleaned.splitlines():
        line = raw.strip()
        if not line:
            continue
        if any(pat in line for pat in _NOISE_PATTERNS):
            continue
        kept.append(raw)

    summary = "\n".join(kept).strip() or log.strip()
    return summary[:2000]


def _load_meta(meta_path: Path) -> GeneratedSheetInfo | None:
    if not meta_path.is_file():
        return None
    try:
        return GeneratedSheetInfo.model_validate_json(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def list_generated_sheets(config: RFBConfig, limit: int = 30) -> list[GeneratedSheetInfo]:
    """List generated scratch sheets newest-first."""
    gen_dir = config.generated_dir
    if not gen_dir.is_dir():
        return []

    items: list[GeneratedSheetInfo] = []
    for entry in gen_dir.iterdir():
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        info = _load_meta(entry / "meta.json")
        if info is not None:
            items.append(info)

    items.sort(key=lambda s: s.created_at, reverse=True)
    return items[:limit]


def get_generated_sheet(config: RFBConfig, sheet_id: str) -> GeneratedSheetInfo | None:
    if not _SAFE_ID_RE.match(sheet_id):
        return None
    target_dir = (config.generated_dir / sheet_id).resolve()
    if not target_dir.is_relative_to(config.generated_dir):
        return None
    return _load_meta(target_dir / "meta.json")


def render_generated_sheet(
    config: RFBConfig,
    *,
    title: str,
    lilypond_body: str,
    subtitle: str = "",
    base_piece_id: str | None = None,
    open_in_pane: int = 2,
    sheet_id: str | None = None,
    chapter: str = "practice",
    source_image_url: str = "",
    fail_on_barcheck: bool = False,
    publish_event: bool = True,
    event_bus: EventBus | None = None,
    notify_api_url: str | None = None,
    timeout_seconds: float = 25.0,
) -> dict[str, Any]:
    """Compile LilyPond markup into ``.generated/<sheet_id>/page-*.svg``."""
    lily_bin = config.resolve_lilypond_binary()
    if not lily_bin:
        return {
            "ok": False,
            "errors": "LilyPond binary not found on PATH or /opt/homebrew/bin/lilypond.",
        }

    lib_dir = config.library_dir
    gen_dir = config.generated_dir.resolve()
    gen_dir.mkdir(parents=True, exist_ok=True)

    if sheet_id is not None:
        if not _SAFE_ID_RE.match(sheet_id):
            return {"ok": False, "errors": f"Invalid sheet_id: {sheet_id!r}"}
        target_id = sheet_id
    else:
        target_id = f"{_slugify(title)}-{uuid.uuid4().hex[:6]}"

    final_dir = (gen_dir / target_id).resolve()
    if not final_dir.is_relative_to(gen_dir):
        return {"ok": False, "errors": f"Invalid sheet path: {target_id!r}"}

    prev_meta = _load_meta(final_dir / "meta.json") if final_dir.is_dir() else None
    next_version = (prev_meta.version + 1) if prev_meta is not None else 1
    eff_source_image = source_image_url or (prev_meta.source_image_url if prev_meta else "")
    eff_chapter = chapter if chapter != "practice" or not prev_meta else prev_meta.chapter
    eff_saved_to = prev_meta.saved_to if prev_meta else None

    tmp_dir = gen_dir / f".tmp-{uuid.uuid4().hex[:8]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    try:
        ily_source = wrap_lilypond_body(title, lilypond_body, subtitle=subtitle)
        sheet_ily = tmp_dir / "sheet.ily"
        sheet_ily.write_text(ily_source, encoding="utf-8")

        raw_regions = tmp_dir / "raw_regions.jsonl"
        raw_regions.unlink(missing_ok=True)
        region_hook = Path(__file__).resolve().parent.parent / "renderer" / "region_extractor.ily"
        esc_raw = str(raw_regions).replace("\\", "\\\\").replace('"', '\\"')
        esc_hook = str(region_hook).replace("\\", "\\\\").replace('"', '\\"')

        settings_path = tmp_dir / "rfb_settings.ily"
        settings_lines = [
            '\\version "2.24.0"',
            '\\include "style/realbook-style.ily"',
            f'#(define rfb-regions-out-path "{esc_raw}")',
        ]
        if region_hook.is_file():
            settings_lines.append(f'\\include "{esc_hook}"')
        settings_path.write_text("\n".join(settings_lines) + "\n", encoding="utf-8")

        cmd = [
            lily_bin,
            "-I",
            str(lib_dir),
        ]
        lilyjazz_otf = lib_dir / "fonts" / "lilyjazz" / "otf"
        if lilyjazz_otf.is_dir():
            cmd.extend(["-I", str(lilyjazz_otf)])
        cmd.extend([
            "-dbackend=cairo",
            "--svg",
            f"-dinclude-settings={settings_path}",
            "-o",
            str(tmp_dir / "page"),
            str(sheet_ily),
        ])
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(lib_dir),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "errors": f"LilyPond compilation timed out after {timeout_seconds:.0f}s.",
                "lilypond_source": ily_source,
            }

        combined_log = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode != 0:
            return {
                "ok": False,
                "errors": clean_lilypond_errors(combined_log, tmp_dir=tmp_dir),
                "lilypond_source": ily_source,
            }

        barcheck_warnings = extract_barcheck_warnings(combined_log, tmp_dir=tmp_dir)
        if fail_on_barcheck and barcheck_warnings:
            return {
                "ok": False,
                "errors": (
                    "LilyPond reported bar-check warnings (beat count mismatch):\n"
                    + "\n---\n".join(barcheck_warnings)
                ),
                "barcheck_warnings": barcheck_warnings,
                "lilypond_source": ily_source,
            }

        single_svg = tmp_dir / "page.svg"
        if single_svg.is_file() and not (tmp_dir / "page-1.svg").is_file():
            single_svg.rename(tmp_dir / "page-1.svg")

        svg_files = sorted(
            tmp_dir.glob("page-*.svg"),
            key=lambda p: int(p.stem.split("-")[1]),
        )
        if not svg_files:
            return {
                "ok": False,
                "errors": (
                    "LilyPond succeeded but emitted no SVG pages. "
                    + clean_lilypond_errors(combined_log, tmp_dir=tmp_dir)
                ),
                "lilypond_source": ily_source,
            }

        try:
            regions_doc = build_regions_document(
                raw_regions,
                svg_files,
                ily_source=ily_source,
            )
            (tmp_dir / "regions.json").write_text(
                json.dumps(regions_doc, ensure_ascii=False), encoding="utf-8"
            )
        except Exception:
            (tmp_dir / "regions.json").write_text('{"pages": []}', encoding="utf-8")
        finally:
            raw_regions.unlink(missing_ok=True)

        settings_path.unlink(missing_ok=True)
        page_count = len(svg_files)
        v_qs = f"?v={next_version}" if next_version > 1 else ""
        urls = [
            f"/api/generated/{target_id}/pages/{i}.svg{v_qs}"
            for i in range(1, page_count + 1)
        ]
        regions_url = f"/api/generated/{target_id}/regions{v_qs}"
        info = GeneratedSheetInfo(
            sheet_id=target_id,
            title=title,
            subtitle=subtitle,
            base_piece_id=base_piece_id,
            open_in_pane=open_in_pane if open_in_pane in (1, 2, 3) else 2,
            created_at=datetime.now(UTC).isoformat(),
            pages=page_count,
            urls=urls,
            saved_to=eff_saved_to,
            regions_url=regions_url,
            source_image_url=eff_source_image,
            chapter=eff_chapter,
            version=next_version,
            warnings=barcheck_warnings,
        )
        (tmp_dir / "meta.json").write_text(info.model_dump_json(indent=2), encoding="utf-8")

        if final_dir.exists():
            # Update existing directory in place while preserving staged source.<ext>.
            for old_svg in final_dir.glob("page-*.svg"):
                old_svg.unlink(missing_ok=True)
            for item in tmp_dir.iterdir():
                dest = final_dir / item.name
                shutil.move(str(item), str(dest))
        else:
            tmp_dir.rename(final_dir)

        payload = info.model_dump()
        if publish_event:
            if event_bus is not None:
                event_bus.publish("sheet_rendered", payload)
            elif notify_api_url:
                try:
                    httpx.post(
                        f"{notify_api_url.rstrip('/')}/api/generated/notify",
                        json=payload,
                        timeout=2.0,
                    )
                except Exception:
                    pass

        return {
            "ok": True,
            "sheet_id": target_id,
            "title": title,
            "subtitle": subtitle,
            "pages": page_count,
            "urls": urls,
            "open_in_pane": info.open_in_pane,
            "version": next_version,
            "warnings": barcheck_warnings,
            "sheet": payload,
        }
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)


def patch_generated_sheet(
    config: RFBConfig,
    *,
    sheet_id: str,
    updated_lilypond_body: str,
    title: str | None = None,
    subtitle: str | None = None,
    event_bus: EventBus | None = None,
    notify_api_url: str | None = None,
) -> dict[str, Any]:
    """Recompile and update an existing generated scratch sheet in place."""
    existing = get_generated_sheet(config, sheet_id)
    if existing is None:
        return {"ok": False, "errors": f"Generated sheet not found: {sheet_id}"}

    eff_title = (title if title is not None else existing.title) or existing.title
    eff_subtitle = subtitle if subtitle is not None else existing.subtitle
    return render_generated_sheet(
        config,
        title=eff_title,
        lilypond_body=updated_lilypond_body,
        subtitle=eff_subtitle,
        base_piece_id=existing.base_piece_id,
        open_in_pane=existing.open_in_pane,
        sheet_id=existing.sheet_id,
        chapter=existing.chapter,
        source_image_url=existing.source_image_url,
        event_bus=event_bus,
        notify_api_url=notify_api_url,
    )


def save_generated_sheet_to_library(
    config: RFBConfig,
    catalog: LibraryCatalog,
    *,
    sheet_id: str,
    destination: str = "practice",
    filename: str | None = None,
    append_to_piece_id: str | None = None,
    event_bus: EventBus | None = None,
    notify_api_url: str | None = None,
) -> dict[str, Any]:
    """Persist a generated scratch sheet into ``library/`` with strict path validation."""
    if not _SAFE_ID_RE.match(sheet_id):
        raise ValueError(f"Invalid sheet_id: {sheet_id!r}")

    gen_dir = config.generated_dir.resolve()
    src_dir = (gen_dir / sheet_id).resolve()
    if not src_dir.is_relative_to(gen_dir) or not src_dir.is_dir():
        raise FileNotFoundError(f"Generated sheet not found: {sheet_id}")

    src_ily = src_dir / "sheet.ily"
    if not src_ily.is_file():
        raise FileNotFoundError(f"Generated sheet source missing for {sheet_id}")

    meta = _load_meta(src_dir / "meta.json")
    lib_dir = config.library_dir.resolve()
    raw_ily = src_ily.read_text(encoding="utf-8")

    appended = False
    if append_to_piece_id:
        record = catalog.get_record(append_to_piece_id)
        if record is None or record.summary.source_type != "lilypond":
            raise ValueError(f"Target LilyPond piece not found: {append_to_piece_id}")
        target = record.source_path.resolve()
        if not target.is_relative_to(lib_dir):
            raise ValueError("Refusing to write outside library directory.")

        body_no_ver = re.sub(
            r'^\s*\\version\s+"[^"]+"\s*',
            "",
            raw_ily,
            count=1,
            flags=re.MULTILINE,
        ).strip()
        existing = target.read_text(encoding="utf-8").rstrip()
        target.write_text(f"{existing}\n\n{body_no_ver}\n", encoding="utf-8")
        appended = True
        saved_piece_id = append_to_piece_id
    else:
        dest_norm = destination.strip().strip("/")
        if "\\" in dest_norm or ".." in dest_norm.split("/"):
            raise ValueError(f"Invalid destination path: {destination!r}")
        if dest_norm == "practice":
            chapter_id = "practice"
            dest_dir = (lib_dir / "practice").resolve()
        elif dest_norm.startswith("songs/"):
            parts = dest_norm.split("/")
            if len(parts) != 2 or not _SAFE_CHAPTER_RE.match(parts[1]):
                raise ValueError(f"Invalid songs chapter destination: {destination!r}")
            chapter_id = parts[1]
            dest_dir = (lib_dir / "songs" / chapter_id).resolve()
        else:
            raise ValueError(
                "destination must be 'practice' or 'songs/<chapter>' (e.g. 'songs/standards')."
            )

        if not dest_dir.is_relative_to(lib_dir):
            raise ValueError("Refusing to write outside library directory.")

        if filename:
            clean_name = filename.strip()
            if not _SAFE_FILENAME_RE.match(clean_name):
                raise ValueError(
                    f"Invalid filename {filename!r}; must match [a-zA-Z0-9][a-zA-Z0-9_-]*(.ily)."
                )
            if not clean_name.endswith(".ily"):
                clean_name += ".ily"
        else:
            stem = _slugify(meta.title if meta else sheet_id, default="generated_sheet")
            clean_name = f"{stem}.ily"

        dest_dir.mkdir(parents=True, exist_ok=True)
        target = (dest_dir / clean_name).resolve()
        if not target.is_relative_to(dest_dir):
            raise ValueError("Refusing path traversal outside destination directory.")

        target.write_text(raw_ily, encoding="utf-8")
        saved_piece_id = f"{chapter_id}__{target.stem}"

    rel_saved = str(target.relative_to(lib_dir))
    if meta is not None:
        meta_dict = meta.model_dump()
        meta_dict["saved_to"] = rel_saved
        (src_dir / "meta.json").write_text(json.dumps(meta_dict, indent=2), encoding="utf-8")

    catalog.refresh()
    if event_bus is not None:
        event_bus.publish(
            "library_updated",
            {"piece_id": saved_piece_id, "saved_path": rel_saved, "appended": appended},
        )
    elif notify_api_url:
        try:
            httpx.post(f"{notify_api_url.rstrip('/')}/api/library/refresh", timeout=2.0)
        except Exception:
            pass

    return {
        "ok": True,
        "saved_path": rel_saved,
        "piece_id": saved_piece_id,
        "appended": appended,
    }
