import { useMemo, useState } from "react";
import {
  BookmarkCheck,
  BookmarkPlus,
  ChevronLeft,
  ChevronRight,
  Pin,
  PinOff,
  Sparkles,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type {
  GeneratedSheetInfo,
  PieceFullDetail,
  RegionsDocument,
  RenderResult,
  ScoreSelection,
  ViewInfo,
} from "../types/rfb";
import { ScoreViewport } from "./ScoreViewport";

interface ScorePaneProps {
  piece: PieceFullDetail | null;
  renderData: RenderResult | null;
  renderLoading: boolean;
  renderError: string | null;
  viewIndex: number;
  subPageIndex: number;
  pinned?: boolean;
  showPinToggle?: boolean;
  generatedSheets?: GeneratedSheetInfo[];
  activeGeneratedId?: string | null;
  onSelectGenerated?: (sheetId: string | null) => void;
  onSaveGenerated?: (sheetId: string) => Promise<void>;
  onTogglePin?: () => void;
  onChangeView: (viewIndex: number, subPageIndex?: number) => void;
  onRetryRender: () => void;
  regions?: RegionsDocument | null;
  selectionActive?: boolean;
  flashedSelection?: ScoreSelection | null;
  onAttachSelection?: (sel: ScoreSelection) => void;
  onElaborateSelection?: (sel: ScoreSelection) => void;
  sourceImageUrl?: string | null;
  onCloseSourceImage?: () => void;
  onCreateVoicingSheet?: (sheet: GeneratedSheetInfo) => void;
}

export function ScorePane({
  piece,
  renderData,
  renderLoading,
  renderError,
  viewIndex,
  subPageIndex,
  pinned = false,
  showPinToggle = false,
  generatedSheets = [],
  activeGeneratedId = null,
  onSelectGenerated,
  onSaveGenerated,
  onTogglePin,
  onChangeView,
  onRetryRender,
  regions = null,
  selectionActive = false,
  flashedSelection = null,
  onAttachSelection,
  onElaborateSelection,
  sourceImageUrl = null,
  onCloseSourceImage,
  onCreateVoicingSheet,
}: ScorePaneProps) {
  const [preferPdf, setPreferPdf] = useState(false);
  const [pdfNumPages, setPdfNumPages] = useState(1);
  const [pdfPage, setPdfPage] = useState(1);
  const [savingGen, setSavingGen] = useState(false);

  const views: ViewInfo[] = useMemo(() => {
    if (renderData?.views && renderData.views.length > 0) {
      return renderData.views;
    }
    return piece?.views ?? [];
  }, [piece, renderData]);

  const activeGenerated = useMemo(
    () => generatedSheets.find((g) => g.sheet_id === activeGeneratedId) ?? null,
    [generatedSheets, activeGeneratedId]
  );

  const safeViewIndex = views.length > 0 ? Math.min(viewIndex, views.length - 1) : 0;
  const activeView = views[safeViewIndex];
  const isPdfMode =
    !activeGenerated &&
    (piece?.source_type === "pdf" || (preferPdf && Boolean(piece?.has_fallback_pdf)));

  const svgUrl = useMemo(() => {
    if (activeGenerated) {
      const safeIdx = Math.min(subPageIndex, Math.max(0, activeGenerated.urls.length - 1));
      return activeGenerated.urls[safeIdx] ?? null;
    }
    if (!piece || isPdfMode || !renderData) return null;
    const pages = activeView?.page_numbers?.length
      ? activeView.page_numbers
      : renderData.bookpart_pages[safeViewIndex] ?? [safeViewIndex + 1];
    const safeSub = Math.min(subPageIndex, Math.max(0, pages.length - 1));
    const pageNum = pages[safeSub] ?? 1;
    return renderData.page_urls[pageNum - 1] ?? null;
  }, [activeGenerated, piece, isPdfMode, renderData, activeView, safeViewIndex, subPageIndex]);

  const currentViewPages = useMemo(() => {
    if (activeGenerated) {
      return Array.from({ length: Math.max(1, activeGenerated.pages) }, (_, i) => i + 1);
    }
    if (!renderData) return [1];
    const p = activeView?.page_numbers?.length
      ? activeView.page_numbers
      : renderData.bookpart_pages[safeViewIndex];
    return p && p.length > 0 ? p : [1];
  }, [activeGenerated, renderData, activeView, safeViewIndex]);

  const currentPageNumber = useMemo(() => {
    if (activeGenerated) {
      return Math.min(subPageIndex, Math.max(0, activeGenerated.urls.length - 1)) + 1;
    }
    if (isPdfMode) return pdfPage;
    const safeSub = Math.min(subPageIndex, Math.max(0, currentViewPages.length - 1));
    return currentViewPages[safeSub] ?? 1;
  }, [activeGenerated, isPdfMode, pdfPage, currentViewPages, subPageIndex]);

  const currentPageRegions = useMemo(() => {
    if (isPdfMode || !regions?.pages) return null;
    return regions.pages.find((p) => p.page === currentPageNumber) ?? null;
  }, [isPdfMode, regions, currentPageNumber]);

  const handleStepPrev = () => {
    if (activeGenerated) {
      if (subPageIndex > 0) onChangeView(safeViewIndex, subPageIndex - 1);
      return;
    }
    if (isPdfMode) {
      setPdfPage((p) => Math.max(1, p - 1));
      return;
    }
    if (subPageIndex > 0) {
      onChangeView(safeViewIndex, subPageIndex - 1);
    } else if (safeViewIndex > 0) {
      const prevIdx = safeViewIndex - 1;
      const prevPages =
        views[prevIdx]?.page_numbers?.length ||
        renderData?.bookpart_pages[prevIdx]?.length ||
        1;
      onChangeView(prevIdx, Math.max(0, prevPages - 1));
    }
  };

  const handleStepNext = () => {
    if (activeGenerated) {
      if (subPageIndex + 1 < activeGenerated.pages) onChangeView(safeViewIndex, subPageIndex + 1);
      return;
    }
    if (isPdfMode) {
      setPdfPage((p) => Math.min(pdfNumPages, p + 1));
      return;
    }
    if (subPageIndex + 1 < currentViewPages.length) {
      onChangeView(safeViewIndex, subPageIndex + 1);
    } else if (safeViewIndex + 1 < views.length) {
      onChangeView(safeViewIndex + 1, 0);
    }
  };

  if (sourceImageUrl) {
    return (
      <div className="flex h-full w-full flex-col overflow-hidden bg-stand-bg">
        <div className="flex h-9 shrink-0 items-center justify-between gap-1.5 border-b border-stand-border bg-stand-surface/90 px-2.5">
          <span className="truncate text-xs font-medium text-stand-ivory">Source Image</span>
          {onCloseSourceImage && (
            <button
              type="button"
              onClick={onCloseSourceImage}
              title="Return to Lead Sheet"
              className="flex h-7 w-7 items-center justify-center rounded text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        <div className="min-h-0 flex-1">
          <ScoreViewport mode="image" imageUrl={sourceImageUrl} />
        </div>
      </div>
    );
  }

  if (!piece && !activeGenerated) {
    return (
      <div className="flex h-full items-center justify-center bg-stand-bg p-6 text-center text-xs text-stand-muted">
        Select a chart from the sidebar.
      </div>
    );
  }

  const canPrev = activeGenerated
    ? subPageIndex > 0
    : isPdfMode
      ? pdfPage > 1
      : safeViewIndex > 0 || subPageIndex > 0;
  const canNext = activeGenerated
    ? subPageIndex + 1 < activeGenerated.pages
    : isPdfMode
      ? pdfPage < pdfNumPages
      : safeViewIndex + 1 < views.length || subPageIndex + 1 < currentViewPages.length;

  const counterText = activeGenerated
    ? `${subPageIndex + 1}/${activeGenerated.pages}`
    : isPdfMode
      ? `${pdfPage}/${pdfNumPages}`
      : currentViewPages.length > 1
        ? `${safeViewIndex + 1}/${views.length}·${subPageIndex + 1}`
        : `${safeViewIndex + 1}/${Math.max(1, views.length)}`;

  const selectValue = activeGenerated
    ? `gen:${activeGenerated.sheet_id}`
    : isPdfMode
      ? "pdf"
      : `view:${safeViewIndex}`;

  const handleSelectChange = (raw: string) => {
    if (raw.startsWith("gen:")) {
      onSelectGenerated?.(raw.slice(4));
      onChangeView(safeViewIndex, 0);
      return;
    }
    onSelectGenerated?.(null);
    if (raw === "pdf") {
      setPreferPdf(true);
      setPdfPage(1);
      return;
    }
    setPreferPdf(false);
    const idx = Number.parseInt(raw.slice(5), 10);
    if (!Number.isNaN(idx)) {
      onChangeView(idx, 0);
    }
  };

  const handleSave = async () => {
    if (!activeGenerated || !onSaveGenerated || savingGen) return;
    setSavingGen(true);
    try {
      await onSaveGenerated(activeGenerated.sheet_id);
    } finally {
      setSavingGen(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-stand-bg">
      {/* Single slim 36px pane header */}
      <div className="flex h-9 shrink-0 items-center justify-between gap-1.5 border-b border-stand-border bg-stand-surface/90 px-2">
        <select
          value={selectValue}
          onChange={(e) => handleSelectChange(e.target.value)}
          aria-label="Select score view"
          className="min-w-0 max-w-[70%] truncate rounded-md border border-transparent bg-transparent px-1.5 py-1 text-xs font-medium text-stand-ivory transition hover:border-stand-border hover:bg-stand-bg focus:border-stand-amber focus:bg-stand-bg focus:outline-none"
        >
          {views.map((v) => {
            const pageCount = v.page_numbers?.length || v.estimated_pages || 1;
            return (
              <option key={v.index} value={`view:${v.index}`}>
                {v.short_title}
                {pageCount > 1 ? ` (${pageCount}p)` : ""}
              </option>
            );
          })}
          {piece?.source_type === "lilypond" && piece.has_fallback_pdf && (
            <option value="pdf">Fallback PDF</option>
          )}
          {generatedSheets.length > 0 && (
            <optgroup label="Generated">
              {generatedSheets.map((g) => (
                <option key={g.sheet_id} value={`gen:${g.sheet_id}`}>
                  ✦ {g.title} ({g.pages}p)
                </option>
              ))}
            </optgroup>
          )}
        </select>

        <div className="flex shrink-0 items-center gap-1">
          {activeGenerated && onCreateVoicingSheet && (
            <button
              type="button"
              onClick={() => onCreateVoicingSheet(activeGenerated)}
              title="Generate companion Rootless Voicing Sheet"
              className="inline-flex h-6 items-center gap-1 rounded border border-stand-border bg-stand-bg px-2 text-[11px] font-medium text-stand-ivory transition hover:border-stand-amber hover:text-stand-amber"
            >
              <Sparkles className="h-3 w-3 text-stand-amber" />
              <span className="hidden sm:inline">+ Voicing Sheet</span>
            </button>
          )}

          {activeGenerated && onSaveGenerated && (
            <button
              type="button"
              onClick={() => void handleSave()}
              disabled={savingGen || Boolean(activeGenerated.saved_to)}
              title={
                activeGenerated.saved_to
                  ? `Saved to ${activeGenerated.saved_to}`
                  : "Save generated sheet to library"
              }
              className={`inline-flex h-6 items-center gap-1 rounded px-2 text-[11px] font-medium transition ${
                activeGenerated.saved_to
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-stand-amber/15 text-stand-amber hover:bg-stand-amber hover:text-stand-bg"
              }`}
            >
              {activeGenerated.saved_to ? (
                <>
                  <BookmarkCheck className="h-3 w-3" />
                  <span>Saved</span>
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3 w-3" />
                  <span>Save</span>
                </>
              )}
            </button>
          )}

          <div className="flex items-center">
            <button
              type="button"
              onClick={handleStepPrev}
              disabled={!canPrev}
              title="Previous view / page"
              className="flex h-7 w-6 items-center justify-center rounded text-stand-muted transition hover:bg-stand-elevated hover:text-stand-ivory disabled:opacity-30"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="min-w-[30px] text-center font-mono text-[11px] text-stand-muted">
              {counterText}
            </span>
            <button
              type="button"
              onClick={handleStepNext}
              disabled={!canNext}
              title="Next view / page"
              className="flex h-7 w-6 items-center justify-center rounded text-stand-muted transition hover:bg-stand-elevated hover:text-stand-ivory disabled:opacity-30"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {showPinToggle && onTogglePin && !activeGenerated && (
            <button
              type="button"
              onClick={onTogglePin}
              title={pinned ? "Pinned to Lead Sheet (click to unpin)" : "Pin Lead Sheet"}
              className={`flex h-7 w-7 items-center justify-center rounded transition ${
                pinned
                  ? "text-stand-amber hover:bg-stand-elevated"
                  : "text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
              }`}
            >
              {pinned ? <Pin className="h-3.5 w-3.5" /> : <PinOff className="h-3.5 w-3.5" />}
            </button>
          )}
        </div>
      </div>

      {/* Viewport */}
      <div className="min-h-0 flex-1">
        <ScoreViewport
          mode={isPdfMode ? "pdf" : "svg"}
          svgUrl={svgUrl}
          pdfUrl={isPdfMode && piece ? api.getPdfUrl(piece.id) : null}
          pdfPage={pdfPage}
          loading={!activeGenerated && !isPdfMode && renderLoading}
          error={!activeGenerated && !isPdfMode ? renderError : null}
          fallbackPdfAvailable={!activeGenerated && Boolean(piece?.has_fallback_pdf)}
          selectionActive={selectionActive}
          pageRegions={currentPageRegions}
          pieceId={activeGenerated ? null : piece?.id ?? null}
          generatedSheetId={activeGenerated?.sheet_id ?? null}
          pieceTitle={activeGenerated?.title ?? piece?.title ?? ""}
          viewIndex={activeGenerated ? 0 : safeViewIndex}
          viewTitle={activeGenerated ? activeGenerated.title : activeView?.short_title ?? ""}
          pageNumber={currentPageNumber}
          flashedSelection={flashedSelection}
          onAttachSelection={onAttachSelection}
          onElaborateSelection={onElaborateSelection}
          onRetry={onRetryRender}
          onSwitchToPdf={() => {
            setPreferPdf(true);
            setPdfPage(1);
          }}
          onPdfNumPages={setPdfNumPages}
        />
      </div>
    </div>
  );
}
