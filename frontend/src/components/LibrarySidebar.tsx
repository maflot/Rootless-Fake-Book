import { useMemo, useState } from "react";
import {
  BookmarkCheck,
  BookmarkPlus,
  BookOpen,
  ChevronDown,
  ChevronRight,
  FileText,
  ImagePlus,
  Pin,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import type { ChapterGroup, GeneratedSheetInfo, PieceSummary } from "../types/rfb";

interface LibrarySidebarProps {
  chapters: ChapterGroup[];
  generatedSheets: GeneratedSheetInfo[];
  selectedPieceId: string | null;
  activeGeneratedId: string | null;
  pinnedRefPieceId: string | null;
  loading: boolean;
  refreshing: boolean;
  searchInputRef: React.RefObject<HTMLInputElement>;
  onSelectPiece: (pieceId: string) => void;
  onOpenGeneratedSheet: (sheet: GeneratedSheetInfo) => void;
  onSaveGeneratedSheet: (sheetId: string) => Promise<void>;
  onPinReferencePiece: (pieceId: string) => void;
  onRefresh: () => void;
  onOpenImport?: () => void;
  onDropImageFile?: (file: File) => void;
  onCloseMobile?: () => void;
}

function normalizeMusicalText(value: string): string {
  return value
    .toLowerCase()
    .replace(/♭/g, "b")
    .replace(/♯/g, "#")
    .replace(/[–—-]/g, " ");
}

export function LibrarySidebar({
  chapters,
  generatedSheets,
  selectedPieceId,
  activeGeneratedId,
  pinnedRefPieceId,
  loading,
  refreshing,
  searchInputRef,
  onSelectPiece,
  onOpenGeneratedSheet,
  onSaveGeneratedSheet,
  onPinReferencePiece,
  onRefresh,
  onOpenImport,
  onDropImageFile,
  onCloseMobile,
}: LibrarySidebarProps) {
  const [query, setQuery] = useState("");
  const [chapterFilter, setChapterFilter] = useState<string>("all");
  const [keyFilter, setKeyFilter] = useState<string>("all");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const allKeys = useMemo(() => {
    const keys = new Set<string>();
    for (const ch of chapters) {
      for (const p of ch.pieces) {
        if (p.key) keys.add(p.key);
      }
    }
    return Array.from(keys).sort();
  }, [chapters]);

  const filteredChapters = useMemo(() => {
    const q = normalizeMusicalText(query.trim());
    return chapters
      .filter((ch) => chapterFilter === "all" || ch.id === chapterFilter)
      .map((ch) => {
        const pieces = ch.pieces.filter((p) => {
          if (keyFilter !== "all" && p.key !== keyFilter) return false;
          if (!q) return true;
          const haystack = normalizeMusicalText(
            `${p.title} ${p.subtitle} ${p.composer} ${p.key} ${p.chapter_label} ${p.views.join(" ")}`
          );
          return haystack.includes(q);
        });
        return { ...ch, pieces };
      })
      .filter((ch) => ch.pieces.length > 0);
  }, [chapters, chapterFilter, keyFilter, query]);

  const filteredGenerated = useMemo(() => {
    const q = normalizeMusicalText(query.trim());
    if (!q) return generatedSheets;
    return generatedSheets.filter((g) =>
      normalizeMusicalText(`${g.title} ${g.subtitle}`).includes(q)
    );
  }, [generatedSheets, query]);

  const toggleChapter = (id: string) => {
    setCollapsed((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <aside
      onDragOver={(e) => {
        if (onDropImageFile) e.preventDefault();
      }}
      onDrop={(e) => {
        const f = e.dataTransfer.files?.[0];
        if (f && onDropImageFile && (/^image\/(png|jpeg|jpg|webp)$/i.test(f.type) || /\.(png|jpe?g|webp)$/i.test(f.name))) {
          e.preventDefault();
          e.stopPropagation();
          onDropImageFile(f);
        }
      }}
      className="flex h-full w-full flex-col border-r border-stand-border bg-stand-surface"
    >
      <div className="flex h-9 items-center justify-between border-b border-stand-border px-3">
        <div className="flex items-center gap-2">
          <BookOpen className="h-3.5 w-3.5 text-stand-amber" />
          <span className="text-[11px] font-semibold uppercase tracking-wider text-stand-ivory">
            Repertoire
          </span>
        </div>
        <div className="flex items-center gap-1">
          {onOpenImport && (
            <button
              type="button"
              onClick={onOpenImport}
              title="Import lead sheet image (PNG/JPG/WebP)"
              className="inline-flex h-7 items-center gap-1 rounded px-1.5 text-[11px] font-medium text-stand-muted transition hover:bg-stand-elevated hover:text-stand-amber"
            >
              <ImagePlus className="h-3.5 w-3.5" />
              <span>Import</span>
            </button>
          )}
          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing}
            title="Rescan library folder"
            className="flex h-7 w-7 items-center justify-center rounded text-stand-muted transition hover:bg-stand-elevated hover:text-stand-ivory disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
          </button>
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close library"
              className="flex h-7 w-7 items-center justify-center rounded text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      <div className="space-y-2 border-b border-stand-border p-2.5">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-stand-muted" />
          <input
            ref={searchInputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search title, key (Eb)..."
            className="w-full rounded-lg border border-stand-border bg-stand-bg py-1.5 pl-8 pr-7 text-xs text-stand-ivory placeholder:text-stand-muted/70 focus:border-stand-amber focus:outline-none"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery("")}
              className="absolute right-2 top-2 text-stand-muted hover:text-stand-ivory"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="flex flex-wrap gap-1">
          <button
            type="button"
            onClick={() => setChapterFilter("all")}
            className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
              chapterFilter === "all"
                ? "bg-stand-amber text-stand-bg"
                : "bg-stand-elevated text-stand-muted hover:text-stand-ivory"
            }`}
          >
            All
          </button>
          {chapters.map((ch) => (
            <button
              key={ch.id}
              type="button"
              onClick={() => setChapterFilter(ch.id === chapterFilter ? "all" : ch.id)}
              className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition ${
                chapterFilter === ch.id
                  ? "bg-stand-amber text-stand-bg"
                  : "bg-stand-elevated text-stand-muted hover:text-stand-ivory"
              }`}
            >
              {ch.label}
            </button>
          ))}
        </div>

        {allKeys.length > 0 && (
          <select
            value={keyFilter}
            onChange={(e) => setKeyFilter(e.target.value)}
            aria-label="Filter by key"
            className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
          >
            <option value="all">All Keys</option>
            {allKeys.map((k) => (
              <option key={k} value={k}>
                Key: {k}
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-2 py-2">
        {loading ? (
          <div className="p-4 text-center text-xs text-stand-muted">Scanning library...</div>
        ) : (
          <div className="space-y-3">
            {filteredGenerated.length > 0 && chapterFilter === "all" && (
              <div>
                <div className="mb-1 flex items-center justify-between px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-stand-amber">
                  <span>Generated</span>
                  <span className="rounded bg-stand-elevated px-1.5 py-0.5 text-[10px] text-stand-muted">
                    {filteredGenerated.length}
                  </span>
                </div>
                <div className="space-y-1">
                  {filteredGenerated.map((g) => {
                    const isActive = g.sheet_id === activeGeneratedId;
                    return (
                      <div
                        key={g.sheet_id}
                        className={`flex items-center justify-between gap-1 rounded-lg border px-2 py-1.5 transition ${
                          isActive
                            ? "border-stand-amber/60 bg-stand-amber/10"
                            : "border-transparent bg-stand-bg/40 hover:border-stand-border hover:bg-stand-elevated/70"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => onOpenGeneratedSheet(g)}
                          className="min-w-0 flex-1 text-left"
                        >
                          <div className="truncate text-xs font-medium text-stand-ivory">
                            {g.title}
                          </div>
                          <div className="text-[10px] text-stand-muted">{g.pages}p</div>
                        </button>
                        <button
                          type="button"
                          onClick={() => void onSaveGeneratedSheet(g.sheet_id)}
                          disabled={Boolean(g.saved_to)}
                          title={g.saved_to ? `Saved: ${g.saved_to}` : "Save to library"}
                          className={`flex h-6 w-6 shrink-0 items-center justify-center rounded ${
                            g.saved_to
                              ? "text-emerald-300"
                              : "text-stand-muted hover:bg-stand-bg hover:text-stand-amber"
                          }`}
                        >
                          {g.saved_to ? (
                            <BookmarkCheck className="h-3.5 w-3.5" />
                          ) : (
                            <BookmarkPlus className="h-3.5 w-3.5" />
                          )}
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {filteredChapters.length === 0 ? (
              <div className="p-4 text-center text-xs text-stand-muted">
                No matching charts found.
              </div>
            ) : (
              filteredChapters.map((ch) => {
                const isCollapsed = Boolean(collapsed[ch.id]);
                return (
                  <div key={ch.id}>
                    <button
                      type="button"
                      onClick={() => toggleChapter(ch.id)}
                      className="mb-1 flex w-full items-center justify-between rounded px-1.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-stand-muted hover:text-stand-ivory"
                    >
                      <span className="flex items-center gap-1">
                        {isCollapsed ? (
                          <ChevronRight className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                        {ch.label}
                      </span>
                      <span className="rounded bg-stand-elevated px-1.5 py-0.5 text-[10px]">
                        {ch.pieces.length}
                      </span>
                    </button>

                    {!isCollapsed && (
                      <div className="space-y-1">
                        {ch.pieces.map((piece: PieceSummary) => {
                          const active = piece.id === selectedPieceId;
                          const pinnedRef = piece.id === pinnedRefPieceId;
                          return (
                            <div
                              key={piece.id}
                              className={`group rounded-lg border transition ${
                                active
                                  ? "border-stand-amber/60 bg-stand-amber/10"
                                  : "border-transparent bg-stand-bg/40 hover:border-stand-border hover:bg-stand-elevated/70"
                              }`}
                            >
                              <button
                                type="button"
                                onClick={() => onSelectPiece(piece.id)}
                                className="w-full px-2.5 py-1.5 text-left"
                              >
                                <div className="flex items-start justify-between gap-1.5">
                                  <span
                                    className={`text-xs font-semibold leading-snug ${
                                      active ? "text-stand-amber" : "text-stand-ivory"
                                    }`}
                                  >
                                    {piece.title}
                                  </span>
                                  {piece.source_type === "pdf" && (
                                    <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-stand-muted" />
                                  )}
                                </div>

                                <div className="mt-1 flex flex-wrap items-center gap-1">
                                  {piece.key && (
                                    <span className="rounded bg-stand-elevated px-1.5 py-0.5 text-[10px] font-medium text-stand-ivory">
                                      {piece.key}
                                    </span>
                                  )}
                                  {piece.time_signature && (
                                    <span className="rounded bg-stand-elevated px-1.5 py-0.5 text-[10px] text-stand-muted">
                                      {piece.time_signature}
                                    </span>
                                  )}
                                  {piece.view_count > 1 && (
                                    <span className="rounded bg-stand-amber/15 px-1.5 py-0.5 text-[10px] font-medium text-stand-amber">
                                      {piece.view_count}v
                                    </span>
                                  )}
                                  {piece.has_annotation && (
                                    <Sparkles className="h-2.5 w-2.5 text-emerald-300" />
                                  )}
                                </div>
                              </button>

                              <div className="flex items-center justify-end border-t border-stand-border/40 px-2 py-0.5 opacity-0 transition group-hover:opacity-100">
                                <button
                                  type="button"
                                  onClick={() => onPinReferencePiece(piece.id)}
                                  className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] transition ${
                                    pinnedRef
                                      ? "bg-stand-amber/20 font-semibold text-stand-amber"
                                      : "text-stand-muted hover:bg-stand-bg hover:text-stand-ivory"
                                  }`}
                                  title="Pin into Pane 3 as reference sheet"
                                >
                                  <Pin className="h-2.5 w-2.5" />
                                  {pinnedRef ? "Pinned" : "Pin Ref"}
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
