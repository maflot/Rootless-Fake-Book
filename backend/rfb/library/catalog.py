"""Auto-discovery and cataloging of LilyPond scores, annotations, and PDFs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from rfb.config import RFBConfig
from rfb.models import (
    CatalogResponse,
    ChapterGroup,
    PieceDetail,
    PieceSummary,
    ViewInfo,
)
from rfb.parser.lilypond import ParsedPiece, parse_lilypond_file, parse_tex_annotation
from rfb.renderer.lilypond_svg import compute_render_sha256, load_cached_manifest

CHAPTER_ORDER = [
    "examples",
    "weihnachten",
    "kinderlieder",
    "standards",
    "anderes",
    "practice",
    "pdfs",
]

CHAPTER_LABELS = {
    "examples": "Examples",
    "weihnachten": "Weihnachten",
    "kinderlieder": "Kinderlieder",
    "standards": "Standards",
    "anderes": "Anderes",
    "practice": "Practice",
    "pdfs": "PDFs",
}


@dataclass
class CatalogRecord:
    """Internal catalog record holding parsed score data and source paths."""

    summary: PieceSummary
    source_path: Path
    fallback_pdf_path: Path | None
    annotation_path: Path | None
    annotation_text: str
    parsed: ParsedPiece | None


class LibraryCatalog:
    """In-memory catalog scanned from ``rfb/library/``."""

    def __init__(self, config: RFBConfig) -> None:
        self.config = config
        self._records: dict[str, CatalogRecord] = {}
        self.refresh()

    def refresh(self) -> None:
        """Rescan ``library/`` and rebuild the piece index."""
        lib_dir = self.config.library_dir
        records: dict[str, CatalogRecord] = {}

        annotations_dir = lib_dir / "annotations"
        pdfs_dir = lib_dir / "pdfs"
        pdf_by_stem: dict[str, Path] = {}
        if pdfs_dir.is_dir():
            for pdf in sorted(pdfs_dir.glob("*.pdf")):
                pdf_by_stem[pdf.stem] = pdf

        matched_pdf_stems: set[str] = set()

        def register_ily(ily_path: Path, chapter_id: str, is_song: bool) -> None:
            piece_id = f"{chapter_id}__{ily_path.stem}"
            parsed = parse_lilypond_file(ily_path, is_song=is_song)
            ann_path = annotations_dir / f"{ily_path.stem}.tex"
            has_ann = ann_path.is_file()
            ann_text = parse_tex_annotation(ann_path) if has_ann else ""

            fallback_pdf = pdf_by_stem.get(ily_path.stem)
            if fallback_pdf is not None:
                matched_pdf_stems.add(ily_path.stem)
            else:
                sibling_pdf = ily_path.with_suffix(".pdf")
                if sibling_pdf.is_file():
                    fallback_pdf = sibling_pdf

            chapter_label = CHAPTER_LABELS.get(
                chapter_id, chapter_id.replace("_", " ").title()
            )
            rel_path = str(ily_path.relative_to(lib_dir))

            summary = PieceSummary(
                id=piece_id,
                title=parsed.title,
                subtitle=parsed.subtitle,
                composer=parsed.composer,
                chapter=chapter_id,
                chapter_label=chapter_label,
                source_type="lilypond",
                key=parsed.key,
                time_signature=parsed.time_signature,
                tempo=parsed.tempo,
                view_count=len(parsed.views),
                views=[v.short_title for v in parsed.views],
                has_fallback_pdf=fallback_pdf is not None,
                has_annotation=has_ann,
                relative_path=rel_path,
            )
            records[piece_id] = CatalogRecord(
                summary=summary,
                source_path=ily_path,
                fallback_pdf_path=fallback_pdf,
                annotation_path=ann_path if has_ann else None,
                annotation_text=ann_text,
                parsed=parsed,
            )

        examples_dir = lib_dir / "examples"
        if examples_dir.is_dir():
            for ily in sorted(examples_dir.glob("*.ily")):
                if ily.name.startswith("_"):
                    continue
                register_ily(ily, "examples", is_song=True)
            for pdf in sorted(examples_dir.glob("*.pdf")):
                if pdf.with_suffix(".ily").is_file() or pdf.name.startswith("_"):
                    continue
                self._register_native_pdf(records, lib_dir, pdf, "examples")

        songs_dir = lib_dir / "songs"
        if songs_dir.is_dir():
            for chapter_dir in sorted(p for p in songs_dir.iterdir() if p.is_dir()):
                chapter_id = chapter_dir.name.lower()
                for ily in sorted(chapter_dir.glob("*.ily")):
                    if ily.name.startswith("_"):
                        continue
                    register_ily(ily, chapter_id, is_song=True)
                for pdf in sorted(chapter_dir.glob("*.pdf")):
                    if pdf.with_suffix(".ily").is_file() or pdf.name.startswith("_"):
                        continue
                    self._register_native_pdf(records, lib_dir, pdf, chapter_id)

        practice_dir = lib_dir / "practice"
        if practice_dir.is_dir():
            for ily in sorted(practice_dir.glob("*.ily")):
                if ily.name.startswith("_"):
                    continue
                register_ily(ily, "practice", is_song=False)
            for pdf in sorted(practice_dir.glob("*.pdf")):
                if pdf.with_suffix(".ily").is_file() or pdf.name.startswith("_"):
                    continue
                self._register_native_pdf(records, lib_dir, pdf, "practice")

        for stem, pdf in sorted(pdf_by_stem.items()):
            if stem in matched_pdf_stems or stem.startswith("_"):
                continue
            self._register_native_pdf(records, lib_dir, pdf, "pdfs")

        self._records = records

    @staticmethod
    def _register_native_pdf(
        records: dict[str, CatalogRecord],
        lib_dir: Path,
        pdf_path: Path,
        chapter_id: str,
    ) -> None:
        piece_id = f"{chapter_id}__{pdf_path.stem}"
        title = pdf_path.stem.replace("_", " ").replace("-", " ").title()
        chapter_label = CHAPTER_LABELS.get(chapter_id, chapter_id.replace("_", " ").title())
        rel_path = str(pdf_path.relative_to(lib_dir))
        view = ViewInfo(index=0, title=title, short_title="PDF Score", page_numbers=[1])
        parsed = ParsedPiece(title=title, views=[view])
        summary = PieceSummary(
            id=piece_id,
            title=title,
            chapter=chapter_id,
            chapter_label=chapter_label,
            source_type="pdf",
            view_count=1,
            views=["PDF Score"],
            has_fallback_pdf=True,
            has_annotation=False,
            relative_path=rel_path,
        )
        records[piece_id] = CatalogRecord(
            summary=summary,
            source_path=pdf_path,
            fallback_pdf_path=pdf_path,
            annotation_path=None,
            annotation_text="",
            parsed=parsed,
        )

    def get_record(self, piece_id: str) -> CatalogRecord | None:
        return self._records.get(piece_id) or self._records.get(piece_id.replace("/", "__"))

    def list_catalog(self) -> CatalogResponse:
        by_chapter: dict[str, list[PieceSummary]] = {}
        for rec in self._records.values():
            by_chapter.setdefault(rec.summary.chapter, []).append(rec.summary)

        def chapter_sort_key(cid: str) -> tuple[int, str]:
            try:
                return (CHAPTER_ORDER.index(cid), cid)
            except ValueError:
                return (len(CHAPTER_ORDER), cid)

        chapters: list[ChapterGroup] = []
        ordered_pieces: list[PieceSummary] = []
        for cid in sorted(by_chapter.keys(), key=chapter_sort_key):
            pieces = sorted(by_chapter[cid], key=lambda p: p.title.lower())
            label = CHAPTER_LABELS.get(cid, cid.replace("_", " ").title())
            chapters.append(ChapterGroup(id=cid, label=label, pieces=pieces))
            ordered_pieces.extend(pieces)

        return CatalogResponse(
            chapters=chapters,
            pieces=ordered_pieces,
            total_pieces=len(ordered_pieces),
        )

    def get_piece_detail(self, piece_id: str) -> PieceDetail | None:
        rec = self.get_record(piece_id)
        if rec is None:
            return None

        views = [v.model_copy(deep=True) for v in (rec.parsed.views if rec.parsed else [])]
        rendered_pages: list[int] = []
        render_sha256 = ""

        if rec.summary.source_type == "lilypond":
            sha = compute_render_sha256(rec.source_path, self.config.library_dir)
            manifest = load_cached_manifest(self.config.cache_dir, rec.summary.id, sha)
            if manifest is not None:
                render_sha256 = sha
                page_count = int(manifest.get("page_count", 0))
                rendered_pages = list(range(1, page_count + 1))
                bp_pages = manifest.get("bookpart_pages", [])
                for idx, view in enumerate(views):
                    if idx < len(bp_pages):
                        view.page_numbers = list(bp_pages[idx])

        return PieceDetail(
            id=rec.summary.id,
            title=rec.summary.title,
            subtitle=rec.summary.subtitle,
            composer=rec.summary.composer,
            chapter=rec.summary.chapter,
            chapter_label=rec.summary.chapter_label,
            source_type=rec.summary.source_type,
            key=rec.summary.key,
            time_signature=rec.summary.time_signature,
            tempo=rec.summary.tempo,
            views=views,
            annotation_text=rec.annotation_text,
            has_fallback_pdf=rec.summary.has_fallback_pdf,
            relative_path=rec.summary.relative_path,
            rendered_pages=rendered_pages,
            render_sha256=render_sha256,
        )
