"""On-demand LilyPond Cairo-SVG compiler with SHA-256 disk caching."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from rfb.config import RFBConfig
from rfb.models import RenderResult, ViewInfo
from rfb.renderer.regions import build_regions_document

RENDERER_VERSION = "v2"


def compute_render_sha256(piece_path: Path, library_dir: Path) -> str:
    """Compute cache key over piece source, style files, and renderer version."""
    hasher = hashlib.sha256()
    hasher.update(RENDERER_VERSION.encode("utf-8"))
    hasher.update(piece_path.read_bytes())
    for rel in ("style/realbook-style.ily", "style/lilyjazz.ily"):
        style_file = library_dir / rel
        if style_file.is_file():
            hasher.update(rel.encode("utf-8"))
            hasher.update(style_file.read_bytes())
    region_hook = Path(__file__).with_name("region_extractor.ily")
    if region_hook.is_file():
        hasher.update(b"region_extractor.ily")
        hasher.update(region_hook.read_bytes())
    has_lilyjazz = (library_dir / "fonts" / "lilyjazz" / "otf" / "lilyjazz-20.otf").is_file()
    hasher.update(b"lilyjazz:1" if has_lilyjazz else b"lilyjazz:0")
    return hasher.hexdigest()[:16]


def load_cached_manifest(cache_dir: Path, piece_id: str, sha256: str) -> dict | None:
    """Return parsed ``manifest.json`` if all cached SVGs are present on disk."""
    target_dir = cache_dir / piece_id / sha256
    manifest_path = target_dir / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    page_count = int(manifest.get("page_count", 0))
    if page_count < 1:
        return None
    for idx in range(1, page_count + 1):
        if not (target_dir / f"page-{idx}.svg").is_file():
            return None
    return manifest


def _build_bookpart_pages(
    counts: list[int], total_pages: int, views: list[ViewInfo]
) -> list[list[int]]:
    if counts and sum(counts) == total_pages:
        result: list[list[int]] = []
        cursor = 1
        for c in counts:
            result.append(list(range(cursor, cursor + c)))
            cursor += c
        return result

    if views and sum(v.estimated_pages for v in views) == total_pages:
        result = []
        cursor = 1
        for v in views:
            result.append(list(range(cursor, cursor + v.estimated_pages)))
            cursor += v.estimated_pages
        return result

    if views:
        # Fallback: attach one page per view up to total_pages, overflow onto last view.
        result = []
        cursor = 1
        for idx, _ in enumerate(views):
            if cursor <= total_pages:
                if idx == len(views) - 1:
                    result.append(list(range(cursor, total_pages + 1)))
                    cursor = total_pages + 1
                else:
                    result.append([cursor])
                    cursor += 1
            else:
                result.append([])
        return result

    return [list(range(1, total_pages + 1))]


class LilyPondRenderer:
    """Compile LilyPond ``.ily`` charts to Cairo-SVG pages and cache them."""

    def __init__(self, config: RFBConfig) -> None:
        self.config = config
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    async def render_piece(
        self,
        piece_id: str,
        piece_path: Path,
        views: list[ViewInfo],
    ) -> RenderResult:
        """Compile ``piece_path`` to SVGs or return cached pages immediately."""
        lib_dir = self.config.library_dir
        cache_dir = self.config.cache_dir
        sha = compute_render_sha256(piece_path, lib_dir)

        cached = load_cached_manifest(cache_dir, piece_id, sha)
        if cached is not None:
            return self._manifest_to_result(piece_id, sha, cached, views, from_cache=True)

        lock = self._get_lock(f"{piece_id}:{sha}")
        async with lock:
            cached = load_cached_manifest(cache_dir, piece_id, sha)
            if cached is not None:
                return self._manifest_to_result(piece_id, sha, cached, views, from_cache=True)

            manifest = await asyncio.to_thread(
                self._compile_sync, piece_id, piece_path, sha, views
            )
            return self._manifest_to_result(piece_id, sha, manifest, views, from_cache=False)

    def _compile_sync(
        self,
        piece_id: str,
        piece_path: Path,
        sha: str,
        views: list[ViewInfo],
    ) -> dict:
        lily_bin = self.config.resolve_lilypond_binary()
        if not lily_bin:
            raise RuntimeError(
                "LilyPond binary not found on PATH or /opt/homebrew/bin/lilypond."
            )

        lib_dir = self.config.library_dir
        piece_cache_root = self.config.cache_dir / piece_id
        piece_cache_root.mkdir(parents=True, exist_ok=True)
        final_dir = piece_cache_root / sha
        tmp_dir = piece_cache_root / f".tmp-{uuid.uuid4().hex[:8]}"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        try:
            raw_regions = tmp_dir / "raw_regions.jsonl"
            raw_regions.unlink(missing_ok=True)
            region_hook = Path(__file__).with_name("region_extractor.ily")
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
            else:
                settings_lines.extend(
                    [
                        "#(define rfb-bp-idx 0)",
                        "#(define (rfb-page-hook paper pages)",
                        "   (set! rfb-bp-idx (+ rfb-bp-idx 1))",
                        '   (ly:message "RFB_BOOKPART_PAGES:~a:~a" rfb-bp-idx (length pages)))',
                        "\\paper { page-post-process = #rfb-page-hook }",
                    ]
                )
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
                str(piece_path),
            ])
            proc = subprocess.run(
                cmd,
                cwd=str(lib_dir),
                capture_output=True,
                text=True,
                timeout=120,
            )
            combined_log = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if proc.returncode != 0:
                raise RuntimeError(
                    f"LilyPond failed (exit {proc.returncode}) for {piece_path.name}:\n{combined_log}"
                )

            single_svg = tmp_dir / "page.svg"
            if single_svg.is_file() and not (tmp_dir / "page-1.svg").is_file():
                single_svg.rename(tmp_dir / "page-1.svg")

            svg_files = sorted(
                tmp_dir.glob("page-*.svg"),
                key=lambda p: int(p.stem.split("-")[1]),
            )
            if not svg_files:
                raise RuntimeError(
                    f"LilyPond produced no SVG pages for {piece_path.name}:\n{combined_log}"
                )

            bp_counts: list[int] = []
            for m in re.finditer(r"RFB_BOOKPART_PAGES:(\d+):(\d+)", combined_log):
                bp_counts.append(int(m.group(2)))

            total_pages = len(svg_files)
            bookpart_pages = _build_bookpart_pages(bp_counts, total_pages, views)

            try:
                ily_source = piece_path.read_text(encoding="utf-8")
                regions_doc = build_regions_document(
                    raw_regions,
                    svg_files,
                    ily_source=ily_source,
                    bookpart_pages=bookpart_pages,
                )
                (tmp_dir / "regions.json").write_text(
                    json.dumps(regions_doc, ensure_ascii=False), encoding="utf-8"
                )
            except Exception:
                (tmp_dir / "regions.json").write_text('{"pages": []}', encoding="utf-8")
            finally:
                raw_regions.unlink(missing_ok=True)

            settings_path.unlink(missing_ok=True)
            manifest = {
                "piece_id": piece_id,
                "sha256": sha,
                "page_count": total_pages,
                "bookpart_pages": bookpart_pages,
            }
            (tmp_dir / "manifest.json").write_text(
                json.dumps(manifest, indent=2), encoding="utf-8"
            )

            if final_dir.exists():
                shutil.rmtree(final_dir)
            tmp_dir.rename(final_dir)
            return manifest
        finally:
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir, ignore_errors=True)

    @staticmethod
    def _manifest_to_result(
        piece_id: str,
        sha: str,
        manifest: dict,
        views: list[ViewInfo],
        *,
        from_cache: bool,
    ) -> RenderResult:
        page_count = int(manifest["page_count"])
        bp_pages = [list(map(int, grp)) for grp in manifest.get("bookpart_pages", [])]
        updated_views = [v.model_copy(deep=True) for v in views]
        for idx, view in enumerate(updated_views):
            if idx < len(bp_pages):
                view.page_numbers = bp_pages[idx]

        page_urls = [
            f"/api/pieces/{piece_id}/pages/{i}.svg?v={sha}"
            for i in range(1, page_count + 1)
        ]
        return RenderResult(
            piece_id=piece_id,
            sha256=sha,
            cached=from_cache,
            page_count=page_count,
            page_urls=page_urls,
            bookpart_pages=bp_pages,
            views=updated_views,
            regions_url=f"/api/pieces/{piece_id}/regions?v={sha}",
        )
