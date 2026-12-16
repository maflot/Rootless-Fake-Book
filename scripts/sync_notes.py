"""Sync musical source files and LilyPond assets into ``rfb/library/``."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

SOURCE_DIRS = (
    ("songs", "songs"),
    ("practice", "practice"),
    ("annotations", "annotations"),
    ("style", "style"),
    ("fonts/lilyjazz", "fonts/lilyjazz"),
)

SKIP_FILENAMES = {
    ".DS_Store",
    "personal-realbook.pdf",
    "realbook-wrapper.pdf",
    "sheet.pdf",
}

SKIP_SUFFIXES = {
    ".aux",
    ".log",
    ".toc",
    ".fls",
    ".fdb_latexmk",
}


def _should_skip(path: Path) -> bool:
    if ".git" in path.parts:
        return True
    if path.name in SKIP_FILENAMES:
        return True
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    return False


def _copy_tree(src_dir: Path, dst_dir: Path) -> int:
    if not src_dir.exists():
        return 0
    copied = 0
    for item in sorted(src_dir.rglob("*")):
        if item.is_dir() or _should_skip(item):
            continue
        rel = item.relative_to(src_dir)
        target = dst_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        copied += 1
    return copied


def _copy_pdfs(build_dir: Path, dst_dir: Path) -> int:
    if not build_dir.exists():
        return 0
    copied = 0
    for item in sorted(build_dir.glob("*.pdf")):
        if not item.is_file() or _should_skip(item):
            continue
        target = dst_dir / item.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        copied += 1
    return copied


def sync_library(source_root: Path, dest_root: Path, *, skip_pdfs: bool = False) -> dict[str, int]:
    """Copy songs, practice sheets, annotations, styles, fonts, and fallback PDFs."""
    source_root = source_root.resolve()
    dest_root = dest_root.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    for src_rel, dst_rel in SOURCE_DIRS:
        counts[dst_rel] = _copy_tree(source_root / src_rel, dest_root / dst_rel)

    if not skip_pdfs:
        counts["pdfs"] = _copy_pdfs(source_root / "build", dest_root / "pdfs")
    else:
        counts["pdfs"] = 0

    return counts


def main() -> int:
    rfb_root = Path(__file__).resolve().parents[1]
    default_source = rfb_root.parent
    default_dest = rfb_root / "library"

    parser = argparse.ArgumentParser(
        description="Sync LilyPond scores, styles, fonts, annotations, and PDFs into rfb/library/."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=default_source,
        help=f"Source project root (default: {default_source})",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        default=default_dest,
        help=f"Destination library directory (default: {default_dest})",
    )
    parser.add_argument(
        "--skip-pdfs",
        action="store_true",
        help="Do not copy individual fallback PDFs from build/*.pdf",
    )
    args = parser.parse_args()

    counts = sync_library(args.source, args.dest, skip_pdfs=args.skip_pdfs)
    total = sum(counts.values())
    print(f"Synced {total} files from {args.source.resolve()} -> {args.dest.resolve()}")
    for section, count in counts.items():
        print(f"  {section:<16} {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
