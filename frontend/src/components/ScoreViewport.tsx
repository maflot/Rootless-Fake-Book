import { useCallback, useEffect, useRef, useState } from "react";
import {
  TransformComponent,
  TransformWrapper,
  type ReactZoomPanPinchRef,
} from "react-zoom-pan-pinch";
import { GlobalWorkerOptions, getDocument, type PDFDocumentProxy, type RenderTask } from "pdfjs-dist";
import { AlertCircle, Loader2, Maximize2, Minimize2, Minus, Plus } from "lucide-react";
import type { PageRegions, ScoreSelection } from "../types/rfb";
import { ScoreSelectionOverlay } from "./ScoreSelectionOverlay";

GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url
).toString();

interface ScoreViewportProps {
  mode: "svg" | "pdf" | "image";
  svgUrl?: string | null;
  imageUrl?: string | null;
  pdfUrl?: string | null;
  pdfPage?: number;
  loading?: boolean;
  error?: string | null;
  fallbackPdfAvailable?: boolean;
  selectionActive?: boolean;
  pageRegions?: PageRegions | null;
  pieceId?: string | null;
  generatedSheetId?: string | null;
  pieceTitle?: string;
  viewIndex?: number;
  viewTitle?: string;
  pageNumber?: number;
  flashedSelection?: ScoreSelection | null;
  onAttachSelection?: (sel: ScoreSelection) => void;
  onElaborateSelection?: (sel: ScoreSelection) => void;
  onRetry?: () => void;
  onSwitchToPdf?: () => void;
  onPdfNumPages?: (numPages: number) => void;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

export function ScoreViewport({
  mode,
  svgUrl,
  imageUrl,
  pdfUrl,
  pdfPage = 1,
  loading = false,
  error = null,
  fallbackPdfAvailable = false,
  selectionActive = false,
  pageRegions = null,
  pieceId = null,
  generatedSheetId = null,
  pieceTitle = "",
  viewIndex = 0,
  viewTitle = "",
  pageNumber = 1,
  flashedSelection = null,
  onAttachSelection,
  onElaborateSelection,
  onRetry,
  onSwitchToPdf,
  onPdfNumPages,
}: ScoreViewportProps) {
  const transformRef = useRef<ReactZoomPanPinchRef | null>(null);
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const paperRef = useRef<HTMLDivElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const userInteractedRef = useRef(false);

  const [scale, setScale] = useState(1);
  const [fitMode, setFitMode] = useState<"page" | "width">("page");
  const [svgLoading, setSvgLoading] = useState(false);
  const [svgError, setSvgError] = useState<string | null>(null);
  const [pdfDoc, setPdfDoc] = useState<PDFDocumentProxy | null>(null);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [canvasCssSize, setCanvasCssSize] = useState<{ w: number; h: number }>({
    w: 596,
    h: 842,
  });

  const fitView = useCallback((kind: "width" | "page", animateMs = 150) => {
    const t = transformRef.current;
    const vp = viewportRef.current;
    const paper = paperRef.current;
    if (!t || !vp || !paper) return;

    const vw = vp.clientWidth;
    const vh = vp.clientHeight;
    const pw = paper.offsetWidth;
    const ph = paper.offsetHeight;
    if (vw <= 0 || vh <= 0 || pw <= 0 || ph <= 0) return;

    const scaleW = (vw - 16) / pw;
    const scaleH = (vh - 16) / ph;
    const nextScale = clamp(kind === "width" ? scaleW : Math.min(scaleW, scaleH), 0.15, 4);
    const x = Math.max(8, (vw - pw * nextScale) / 2);
    const y = kind === "page" ? Math.max(8, (vh - ph * nextScale) / 2) : 8;

    t.setTransform(x, y, nextScale, animateMs);
    setScale(nextScale);
  }, []);

  // Track SVG / source image transitions and reset auto-fit flag on page/mode change
  useEffect(() => {
    userInteractedRef.current = false;
    setFitMode("page");
    if ((mode === "svg" && svgUrl) || (mode === "image" && imageUrl)) {
      if (imgRef.current?.complete && imgRef.current.naturalWidth > 0) {
        setSvgLoading(false);
        setSvgError(null);
        requestAnimationFrame(() => fitView("page", 0));
      } else {
        setSvgLoading(true);
        setSvgError(null);
      }
    }
  }, [mode, svgUrl, imageUrl, pdfUrl, pdfPage, fitView]);

  // Keep page auto-fitted when container resizes until the user manually zooms/scrolls
  useEffect(() => {
    const vp = viewportRef.current;
    if (!vp) return;
    const observer = new ResizeObserver(() => {
      if (!userInteractedRef.current) {
        requestAnimationFrame(() => fitView("page", 0));
      }
    });
    observer.observe(vp);
    return () => observer.disconnect();
  }, [fitView]);

  // Load PDF document when in PDF mode
  useEffect(() => {
    if (mode !== "pdf" || !pdfUrl) {
      setPdfDoc(null);
      return;
    }
    let cancelled = false;
    let loadedDoc: PDFDocumentProxy | null = null;
    setPdfLoading(true);
    setPdfError(null);

    const task = getDocument(pdfUrl);
    task.promise
      .then((doc) => {
        if (cancelled) {
          void doc.destroy();
          return;
        }
        loadedDoc = doc;
        setPdfDoc(doc);
        onPdfNumPages?.(doc.numPages);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setPdfError(err instanceof Error ? err.message : "Failed to load PDF");
          setPdfLoading(false);
        }
      });

    return () => {
      cancelled = true;
      void task.destroy();
      if (loadedDoc) {
        void loadedDoc.destroy();
      }
    };
  }, [mode, pdfUrl, onPdfNumPages]);

  // Render active PDF page onto canvas
  useEffect(() => {
    if (mode !== "pdf" || !pdfDoc) return;
    let cancelled = false;
    let renderTask: RenderTask | null = null;
    const pageNum = clamp(pdfPage, 1, pdfDoc.numPages);
    setPdfLoading(true);
    setPdfError(null);

    pdfDoc
      .getPage(pageNum)
      .then((page) => {
        if (cancelled || !canvasRef.current) return;
        const baseViewport = page.getViewport({ scale: 1.35 });
        const hiScale = 1.35 * Math.min(2.5, Math.max(1.5, window.devicePixelRatio || 1.5));
        const hiViewport = page.getViewport({ scale: hiScale });

        const canvas = canvasRef.current;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;

        canvas.width = Math.floor(hiViewport.width);
        canvas.height = Math.floor(hiViewport.height);
        setCanvasCssSize({
          w: Math.floor(baseViewport.width),
          h: Math.floor(baseViewport.height),
        });

        renderTask = page.render({ canvasContext: ctx, viewport: hiViewport });
        return renderTask.promise;
      })
      .then(() => {
        if (cancelled) return;
        setPdfLoading(false);
        requestAnimationFrame(() => fitView("page", 0));
      })
      .catch((err: unknown) => {
        if (!cancelled && (err as { name?: string })?.name !== "RenderingCancelledException") {
          setPdfError(err instanceof Error ? err.message : "Failed to render PDF page");
          setPdfLoading(false);
        }
      });

    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [mode, pdfDoc, pdfPage, fitView]);

  // Default scroll/trackpad wheel pans vertically/horizontally; Cmd+Scroll (or Ctrl+Scroll) zooms around cursor.
  useEffect(() => {
    const vp = viewportRef.current;
    if (!vp) return;

    const handleWheel = (e: WheelEvent) => {
      const t = transformRef.current;
      const paper = paperRef.current;
      if (!t || !paper) return;

      const state = t.instance?.transformState;
      if (!state) return;

      e.preventDefault();
      e.stopPropagation();
      userInteractedRef.current = true;

      const unitScale = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 240 : 1;
      const dx = e.deltaX * unitScale;
      const dy = e.deltaY * unitScale;
      const { positionX: curX, positionY: curY, scale: curScale } = state;

      if (e.metaKey || e.ctrlKey) {
        const rect = vp.getBoundingClientRect();
        const pointerX = e.clientX - rect.left;
        const pointerY = e.clientY - rect.top;

        const nextScale = clamp(curScale * Math.exp(-dy * 0.0025), 0.15, 4);
        const ratio = nextScale / curScale;
        const nextX = pointerX - (pointerX - curX) * ratio;
        const nextY = pointerY - (pointerY - curY) * ratio;

        t.setTransform(nextX, nextY, nextScale, 0);
        setScale(nextScale);
        return;
      }

      const vw = vp.clientWidth;
      const vh = vp.clientHeight;
      const scaledW = paper.offsetWidth * curScale;
      const scaledH = paper.offsetHeight * curScale;

      const nextX =
        scaledW <= vw - 16
          ? Math.max(8, (vw - scaledW) / 2)
          : clamp(curX - dx, vw - scaledW - 16, 8);

      const nextY =
        scaledH <= vh - 16
          ? clamp(curY - dy, 8, Math.max(8, vh - scaledH - 8))
          : clamp(curY - dy, vh - scaledH - 16, 8);

      t.setTransform(nextX, nextY, curScale, 0);
    };

    vp.addEventListener("wheel", handleWheel, { passive: false });
    return () => {
      vp.removeEventListener("wheel", handleWheel);
    };
  }, []);

  const effectiveError = error || (mode === "pdf" ? pdfError : svgError);
  const isBusy = loading || (mode === "pdf" ? pdfLoading : svgLoading);

  const toggleFitMode = () => {
    const next = fitMode === "page" ? "width" : "page";
    setFitMode(next);
    userInteractedRef.current = next === "width";
    fitView(next, 150);
  };

  return (
    <div ref={viewportRef} className="relative h-full w-full overflow-hidden bg-[#0a0d13]">
      {effectiveError ? (
        <div className="flex h-full items-center justify-center p-6">
          <div className="max-w-md rounded-xl border border-red-500/40 bg-stand-surface p-5 text-center shadow-xl">
            <AlertCircle className="mx-auto mb-2 h-7 w-7 text-red-400" />
            <div className="text-sm font-semibold text-stand-ivory">
              Could not display score
            </div>
            <p className="mt-1.5 text-xs text-stand-muted">{effectiveError}</p>
            <div className="mt-4 flex justify-center gap-2">
              {onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="rounded-lg bg-stand-amber px-3 py-1.5 text-xs font-semibold text-stand-bg hover:bg-stand-amber/90"
                >
                  Retry
                </button>
              )}
              {fallbackPdfAvailable && onSwitchToPdf && (
                <button
                  type="button"
                  onClick={onSwitchToPdf}
                  className="rounded-lg border border-stand-border bg-stand-elevated px-3 py-1.5 text-xs font-medium text-stand-ivory hover:border-stand-amber"
                >
                  Open PDF
                </button>
              )}
            </div>
          </div>
        </div>
      ) : (
        <TransformWrapper
          ref={transformRef}
          minScale={0.15}
          maxScale={4}
          initialScale={1}
          centerOnInit={false}
          limitToBounds={false}
          wheel={{ disabled: true }}
          panning={{
            wheelPanning: false,
            disabled: selectionActive,
            excluded: selectionActive
              ? ["rfb-select-overlay", "rfb-selection-pill"]
              : ["rfb-selection-pill"],
          }}
          pinch={{ step: 5 }}
          doubleClick={{ disabled: selectionActive, mode: "reset" }}
          onPanningStart={() => {
            userInteractedRef.current = true;
          }}
          onPinchingStart={() => {
            userInteractedRef.current = true;
          }}
          onTransformed={(_, state) => setScale(state.scale)}
        >
          <TransformComponent
            wrapperStyle={{ width: "100%", height: "100%" }}
            contentStyle={{ width: "fit-content", height: "fit-content" }}
          >
            <div
              ref={paperRef}
              className="relative rounded-md bg-stand-paper shadow-2xl ring-1 ring-black/20"
            >
              {((mode === "svg" && svgUrl) || (mode === "image" && imageUrl)) && (
                <img
                  ref={imgRef}
                  src={(mode === "image" ? imageUrl : svgUrl) ?? ""}
                  alt={mode === "image" ? "Imported lead sheet source" : "LilyPond musical score"}
                  draggable={false}
                  onLoad={() => {
                    setSvgLoading(false);
                    requestAnimationFrame(() => fitView("page", 0));
                  }}
                  onError={() => {
                    setSvgLoading(false);
                    setSvgError(
                      mode === "image"
                        ? "Failed to load source image."
                        : "Failed to load rendered SVG page."
                    );
                  }}
                  className="block max-w-none select-none rounded-md"
                />
              )}

              {mode === "pdf" && (
                <canvas
                  ref={canvasRef}
                  style={{
                    width: `${canvasCssSize.w}px`,
                    height: `${canvasCssSize.h}px`,
                  }}
                  className="block select-none rounded-md"
                />
              )}

              {onAttachSelection && onElaborateSelection && (
                <ScoreSelectionOverlay
                  active={selectionActive}
                  scale={scale}
                  pageRegions={pageRegions}
                  pieceId={pieceId}
                  generatedSheetId={generatedSheetId}
                  pieceTitle={pieceTitle}
                  viewIndex={viewIndex}
                  viewTitle={viewTitle}
                  pageNumber={pageNumber}
                  flashedSelection={flashedSelection}
                  onAttachSelection={onAttachSelection}
                  onElaborateSelection={onElaborateSelection}
                />
              )}
            </div>
          </TransformComponent>
        </TransformWrapper>
      )}

      {/* Unobtrusive floating bottom-right zoom pill */}
      {!effectiveError && (
        <div className="absolute bottom-3 right-3 z-20 flex items-center gap-0.5 rounded-full border border-stand-border/80 bg-stand-surface/90 px-1.5 py-0.5 text-[11px] text-stand-ivory opacity-35 shadow-lg backdrop-blur-md transition-opacity focus-within:opacity-100 hover:opacity-100">
          <button
            type="button"
            onClick={() => {
              userInteractedRef.current = true;
              transformRef.current?.zoomOut(0.2);
            }}
            title="Zoom out"
            className="flex h-6 w-6 items-center justify-center rounded-full text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
          >
            <Minus className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={() => {
              userInteractedRef.current = false;
              setFitMode("page");
              fitView("page", 150);
            }}
            title="Fit page (⌘+Scroll to zoom)"
            className="min-w-[38px] rounded px-1 text-center font-mono text-[10px] text-stand-ivory hover:bg-stand-elevated"
          >
            {Math.round(scale * 100)}%
          </button>
          <button
            type="button"
            onClick={() => {
              userInteractedRef.current = true;
              transformRef.current?.zoomIn(0.2);
            }}
            title="Zoom in"
            className="flex h-6 w-6 items-center justify-center rounded-full text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
          >
            <Plus className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={toggleFitMode}
            title={fitMode === "page" ? "Fit width" : "Fit page"}
            className="flex h-6 w-6 items-center justify-center rounded-full text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
          >
            {fitMode === "page" ? (
              <Maximize2 className="h-3 w-3" />
            ) : (
              <Minimize2 className="h-3 w-3" />
            )}
          </button>
        </div>
      )}

      {isBusy && !effectiveError && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-stand-bg/55 backdrop-blur-[1px]">
          <div className="flex items-center gap-2 rounded-xl border border-stand-border bg-stand-surface px-3.5 py-2 text-xs font-medium text-stand-ivory shadow-lg">
            <Loader2 className="h-4 w-4 animate-spin text-stand-amber" />
            <span>
              {loading
                ? "Engraving score..."
                : mode === "pdf"
                  ? "Rendering PDF..."
                  : "Loading..."}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
