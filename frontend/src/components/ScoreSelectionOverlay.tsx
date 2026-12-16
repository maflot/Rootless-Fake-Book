import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MessageSquarePlus, Sparkles, X } from "lucide-react";
import type { BarRegion, PageRegions, ScoreSelection } from "../types/rfb";

interface FlatBar extends BarRegion {
  flatIndex: number;
  sysIndex: number;
}

interface ScoreSelectionOverlayProps {
  active: boolean;
  scale: number;
  pageRegions: PageRegions | null;
  pieceId: string | null;
  generatedSheetId: string | null;
  pieceTitle: string;
  viewIndex: number;
  viewTitle: string;
  pageNumber: number;
  flashedSelection: ScoreSelection | null;
  onAttachSelection: (sel: ScoreSelection) => void;
  onElaborateSelection: (sel: ScoreSelection) => void;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function formatBarTitle(pieceTitle: string, barStart: number | null, barEnd: number | null, page: number): string {
  const shortTitle = pieceTitle || "Score";
  if (barStart === null) {
    return `${shortTitle} · p.${page}`;
  }
  const end = barEnd ?? barStart;
  if (barStart === 0 && end === 0) {
    return `${shortTitle} · Pickup`;
  }
  return barStart === end
    ? `${shortTitle} · Bar ${barStart}`
    : `${shortTitle} · Bars ${barStart}–${end}`;
}

export function ScoreSelectionOverlay({
  active,
  scale,
  pageRegions,
  pieceId,
  generatedSheetId,
  pieceTitle,
  viewIndex,
  viewTitle,
  pageNumber,
  flashedSelection,
  onAttachSelection,
  onElaborateSelection,
}: ScoreSelectionOverlayProps) {
  const overlayRef = useRef<HTMLDivElement | null>(null);
  const dragModeRef = useRef<"bars" | "marquee" | null>(null);
  const dragAnchorIdxRef = useRef<number | null>(null);
  const marqueeStartRef = useRef<{ x: number; y: number } | null>(null);
  const pointerMovedRef = useRef(false);

  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [selectedRange, setSelectedRange] = useState<[number, number] | null>(null);
  const [marqueeRect, setMarqueeRect] = useState<[number, number, number, number] | null>(null);
  const [marqueeCommitted, setMarqueeCommitted] = useState(false);

  const systems = useMemo(() => pageRegions?.systems ?? [], [pageRegions]);

  const flatBars: FlatBar[] = useMemo(() => {
    const out: FlatBar[] = [];
    for (const sys of systems) {
      const sorted = [...sys.bars].sort((a, b) => a.bbox[0] - b.bbox[0]);
      for (const b of sorted) {
        out.push({
          ...b,
          flatIndex: out.length,
          sysIndex: sys.index,
        });
      }
    }
    return out;
  }, [systems]);

  const hasBars = flatBars.length > 0;

  // Reset transient selection when score identity / page changes
  useEffect(() => {
    setHoveredIdx(null);
    setIsDragging(false);
    setSelectedRange(null);
    setMarqueeRect(null);
    setMarqueeCommitted(false);
    dragModeRef.current = null;
    dragAnchorIdxRef.current = null;
  }, [pieceId, generatedSheetId, viewIndex, pageNumber]);

  // Esc clears active draft selection
  useEffect(() => {
    if (!selectedRange && !marqueeRect) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelectedRange(null);
        setMarqueeRect(null);
        setMarqueeCommitted(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedRange, marqueeRect]);

  const getNormPoint = useCallback((clientX: number, clientY: number) => {
    const el = overlayRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    return {
      x: clamp((clientX - rect.left) / rect.width, 0, 1),
      y: clamp((clientY - rect.top) / rect.height, 0, 1),
    };
  }, []);

  const hitTestBar = useCallback(
    (nx: number, ny: number, allowNearest: boolean): number | null => {
      if (flatBars.length === 0) return null;
      for (const b of flatBars) {
        const [bx, by, bw, bh] = b.bbox;
        if (nx >= bx && nx <= bx + bw && ny >= by && ny <= by + bh) {
          return b.flatIndex;
        }
      }
      if (!allowNearest) return null;

      // Nearest bar while dragging across barline gutters or system breaks
      let bestIdx: number | null = null;
      let bestScore = Number.POSITIVE_INFINITY;
      for (const b of flatBars) {
        const [bx, by, bw, bh] = b.bbox;
        const dx = nx < bx ? bx - nx : nx > bx + bw ? nx - (bx + bw) : 0;
        const dy = ny < by ? by - ny : ny > by + bh ? ny - (by + bh) : 0;
        const score = dy * 2.5 + dx;
        if (score < bestScore) {
          bestScore = score;
          bestIdx = b.flatIndex;
        }
      }
      return bestScore < 0.25 ? bestIdx : null;
    },
    [flatBars]
  );

  const clearSelection = useCallback(() => {
    setSelectedRange(null);
    setMarqueeRect(null);
    setMarqueeCommitted(false);
    setIsDragging(false);
    dragModeRef.current = null;
  }, []);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!active || e.button !== 0) return;
    const pt = getNormPoint(e.clientX, e.clientY);
    if (!pt) return;

    e.stopPropagation();
    pointerMovedRef.current = false;

    if (hasBars) {
      const idx = hitTestBar(pt.x, pt.y, false);
      if (idx === null) {
        clearSelection();
        return;
      }
      if (e.shiftKey && selectedRange !== null && dragAnchorIdxRef.current !== null) {
        const anchor = dragAnchorIdxRef.current;
        setSelectedRange([Math.min(anchor, idx), Math.max(anchor, idx)]);
        dragModeRef.current = "bars";
      } else {
        dragAnchorIdxRef.current = idx;
        setSelectedRange([idx, idx]);
        dragModeRef.current = "bars";
      }
      setIsDragging(true);
      e.currentTarget.setPointerCapture(e.pointerId);
    } else {
      marqueeStartRef.current = pt;
      setMarqueeCommitted(false);
      setMarqueeRect([pt.x, pt.y, 0, 0]);
      dragModeRef.current = "marquee";
      setIsDragging(true);
      e.currentTarget.setPointerCapture(e.pointerId);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const pt = getNormPoint(e.clientX, e.clientY);
    if (!pt) return;

    if (dragModeRef.current === "bars") {
      e.stopPropagation();
      const idx = hitTestBar(pt.x, pt.y, true);
      if (idx !== null && dragAnchorIdxRef.current !== null) {
        if (idx !== dragAnchorIdxRef.current) {
          pointerMovedRef.current = true;
        }
        const anchor = dragAnchorIdxRef.current;
        setSelectedRange([Math.min(anchor, idx), Math.max(anchor, idx)]);
        setHoveredIdx(idx);
      }
      return;
    }

    if (dragModeRef.current === "marquee" && marqueeStartRef.current) {
      e.stopPropagation();
      const start = marqueeStartRef.current;
      const x0 = Math.min(start.x, pt.x);
      const y0 = Math.min(start.y, pt.y);
      const w = Math.abs(pt.x - start.x);
      const h = Math.abs(pt.y - start.y);
      if (w > 0.008 || h > 0.008) pointerMovedRef.current = true;
      setMarqueeRect([x0, y0, w, h]);
      return;
    }

    if (!active) {
      if (hoveredIdx !== null) setHoveredIdx(null);
      return;
    }

    if (hasBars) {
      setHoveredIdx(hitTestBar(pt.x, pt.y, false));
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragModeRef.current) return;
    e.stopPropagation();
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    if (dragModeRef.current === "marquee") {
      if (marqueeRect && marqueeRect[2] > 0.015 && marqueeRect[3] > 0.015) {
        setMarqueeCommitted(true);
      } else {
        setMarqueeRect(null);
        setMarqueeCommitted(false);
      }
    }
    dragModeRef.current = null;
    setIsDragging(false);
  };

  const handleDoubleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!active || !hasBars) return;
    const pt = getNormPoint(e.clientX, e.clientY);
    if (!pt) return;
    const idx = hitTestBar(pt.x, pt.y, false);
    if (idx === null) return;

    e.stopPropagation();
    const target = flatBars[idx];
    const matching = target.section
      ? flatBars.filter((b) => b.section === target.section)
      : flatBars.filter((b) => b.sysIndex === target.sysIndex);
    if (matching.length > 0) {
      const start = matching[0].flatIndex;
      const end = matching[matching.length - 1].flatIndex;
      dragAnchorIdxRef.current = start;
      setSelectedRange([start, end]);
    }
  };

  const selectSectionOnPage = (sectionName: string, sysIndex: number) => {
    const matching = sectionName
      ? flatBars.filter((b) => b.section === sectionName)
      : flatBars.filter((b) => b.sysIndex === sysIndex);
    if (matching.length > 0) {
      const start = matching[0].flatIndex;
      const end = matching[matching.length - 1].flatIndex;
      dragAnchorIdxRef.current = start;
      setSelectedRange([start, end]);
    }
  };

  const selectedBars = useMemo(() => {
    if (!selectedRange || flatBars.length === 0) return [];
    const lo = clamp(selectedRange[0], 0, flatBars.length - 1);
    const hi = clamp(selectedRange[1], 0, flatBars.length - 1);
    return flatBars.slice(lo, hi + 1);
  }, [selectedRange, flatBars]);

  const builtSelection: ScoreSelection | null = useMemo(() => {
    if (selectedBars.length > 0) {
      const first = selectedBars[0];
      const last = selectedBars[selectedBars.length - 1];
      let x0 = 1;
      let y0 = 1;
      let x1 = 0;
      let y1 = 0;
      for (const b of selectedBars) {
        x0 = Math.min(x0, b.bbox[0]);
        y0 = Math.min(y0, b.bbox[1]);
        x1 = Math.max(x1, b.bbox[0] + b.bbox[2]);
        y1 = Math.max(y1, b.bbox[1] + b.bbox[3]);
      }
      const bStart = Math.min(first.bar, last.bar);
      const bEnd = Math.max(first.bar, last.bar);
      const section = selectedBars.find((b) => b.section)?.section ?? "";
      return {
        piece_id: pieceId,
        generated_sheet_id: generatedSheetId,
        piece_title: pieceTitle,
        view_index: viewIndex,
        view_title: viewTitle,
        page: pageNumber,
        bar_start: bStart,
        bar_end: bEnd,
        section,
        bbox: [x0, y0, x1 - x0, y1 - y0],
        label: formatBarTitle(pieceTitle, bStart, bEnd, pageNumber),
      };
    }

    if (marqueeCommitted && marqueeRect && marqueeRect[2] > 0.015 && marqueeRect[3] > 0.015) {
      return {
        piece_id: pieceId,
        generated_sheet_id: generatedSheetId,
        piece_title: pieceTitle,
        view_index: viewIndex,
        view_title: viewTitle,
        page: pageNumber,
        bar_start: null,
        bar_end: null,
        section: "",
        bbox: marqueeRect,
        label: formatBarTitle(pieceTitle, null, null, pageNumber),
      };
    }

    return null;
  }, [
    selectedBars,
    marqueeCommitted,
    marqueeRect,
    pieceId,
    generatedSheetId,
    pieceTitle,
    viewIndex,
    viewTitle,
    pageNumber,
  ]);

  const flashedBars = useMemo(() => {
    if (!flashedSelection) return [];
    const matchPiece =
      (flashedSelection.generated_sheet_id &&
        flashedSelection.generated_sheet_id === generatedSheetId) ||
      (!flashedSelection.generated_sheet_id &&
        !generatedSheetId &&
        flashedSelection.piece_id === pieceId);
    if (!matchPiece || flashedSelection.page !== pageNumber) return [];

    if (flashedSelection.bar_start !== null && flatBars.length > 0) {
      const lo = flashedSelection.bar_start;
      const hi = flashedSelection.bar_end ?? lo;
      const bars = flatBars.filter((b) => b.bar >= lo && b.bar <= hi);
      if (bars.length > 0) return bars.map((b) => b.bbox);
    }
    return flashedSelection.bbox ? [flashedSelection.bbox] : [];
  }, [flashedSelection, pieceId, generatedSheetId, pageNumber, flatBars]);

  const hoveredBar = hoveredIdx !== null ? flatBars[hoveredIdx] ?? null : null;
  const uiScale = clamp(1 / Math.max(0.25, scale), 0.7, 2.2);

  const sectionBadges = useMemo(() => {
    const badges: Array<{ sysIndex: number; section: string; x: number; y: number }> = [];
    for (let i = 0; i < systems.length; i += 1) {
      const sys = systems[i];
      if (!sys.section) continue;
      const prevSection = i > 0 ? systems[i - 1].section : "";
      if (sys.has_mark || i === 0 || sys.section !== prevSection) {
        badges.push({
          sysIndex: sys.index,
          section: sys.section,
          x: Math.max(0.012, sys.bbox[0] - 0.032),
          y: sys.bbox[1],
        });
      }
    }
    return badges;
  }, [systems]);

  const anchorBbox = builtSelection?.bbox ?? null;
  const placeBelow = anchorBbox ? anchorBbox[1] < 0.13 : false;

  return (
    <div
      ref={overlayRef}
      onPointerDown={handlePointerDown}
      onMouseDown={(e) => {
        if (active) e.stopPropagation();
      }}
      onTouchStart={(e) => {
        if (active && e.touches.length === 1) e.stopPropagation();
      }}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerLeave={() => {
        if (!dragModeRef.current) setHoveredIdx(null);
      }}
      onDoubleClick={handleDoubleClick}
      className={`rfb-select-overlay absolute inset-0 z-10 select-none ${
        active ? "pointer-events-auto cursor-crosshair touch-none" : "pointer-events-none"
      }`}
    >
      {/* Flashed navigation highlight when clicking a chip in chat history */}
      {flashedBars.map((bbox, idx) => (
        <div
          key={`flash-${idx}`}
          style={{
            left: `${bbox[0] * 100}%`,
            top: `${bbox[1] * 100}%`,
            width: `${bbox[2] * 100}%`,
            height: `${bbox[3] * 100}%`,
          }}
          className="pointer-events-none absolute animate-pulse rounded-sm bg-amber-400/25 ring-2 ring-amber-400"
        />
      ))}

      {/* Hovered bar highlight */}
      {active && hoveredBar && !isDragging && (
        <>
          <div
            style={{
              left: `${hoveredBar.bbox[0] * 100}%`,
              top: `${hoveredBar.bbox[1] * 100}%`,
              width: `${hoveredBar.bbox[2] * 100}%`,
              height: `${hoveredBar.bbox[3] * 100}%`,
            }}
            className="pointer-events-none absolute rounded-sm bg-amber-400/15 ring-1 ring-amber-400/50"
          />
          {!builtSelection && (
            <div
              style={{
                left: `${clamp(hoveredBar.bbox[0] + hoveredBar.bbox[2] * 0.5, 0.12, 0.88) * 100}%`,
                top: `${hoveredBar.bbox[1] * 100}%`,
                transform: `translate(-50%, calc(-100% - 6px)) scale(${uiScale})`,
                transformOrigin: "bottom center",
              }}
              className="pointer-events-none absolute z-20 whitespace-nowrap rounded-md border border-stand-amber/40 bg-stand-surface/95 px-2 py-0.5 text-[11px] font-medium text-stand-ivory shadow-md backdrop-blur-sm"
            >
              {hoveredBar.bar === 0 ? "Pickup" : `Bar ${hoveredBar.bar}`}
              {hoveredBar.chords ? (
                <span className="ml-1.5 text-stand-amber">· {hoveredBar.chords}</span>
              ) : null}
            </div>
          )}
        </>
      )}

      {/* Subtle clickable section badges when active */}
      {active &&
        sectionBadges.map((b) => (
          <button
            key={`sec-${b.sysIndex}-${b.section}`}
            type="button"
            onPointerDown={(e) => e.stopPropagation()}
            onMouseDown={(e) => e.stopPropagation()}
            onTouchStart={(e) => e.stopPropagation()}
            onClick={(e) => {
              e.stopPropagation();
              selectSectionOnPage(b.section, b.sysIndex);
            }}
            style={{
              left: `${b.x * 100}%`,
              top: `${b.y * 100}%`,
              transform: `scale(${uiScale})`,
              transformOrigin: "top right",
            }}
            title={`Select section ${b.section}`}
            className="rfb-selection-pill pointer-events-auto absolute z-20 rounded border border-stand-amber/40 bg-stand-surface/90 px-1 py-0.5 text-[10px] font-semibold text-stand-amber opacity-75 shadow-sm transition hover:opacity-100 hover:ring-1 hover:ring-stand-amber"
          >
            {b.section}
          </button>
        ))}

      {/* Selected bar highlights */}
      {selectedBars.map((b) => (
        <div
          key={`sel-${b.flatIndex}`}
          style={{
            left: `${b.bbox[0] * 100}%`,
            top: `${b.bbox[1] * 100}%`,
            width: `${b.bbox[2] * 100}%`,
            height: `${b.bbox[3] * 100}%`,
          }}
          className="pointer-events-none absolute rounded-sm bg-amber-400/20 ring-1 ring-amber-400/80"
        />
      ))}

      {/* Freehand marquee box */}
      {marqueeRect && marqueeRect[2] > 0.005 && marqueeRect[3] > 0.005 && (
        <div
          style={{
            left: `${marqueeRect[0] * 100}%`,
            top: `${marqueeRect[1] * 100}%`,
            width: `${marqueeRect[2] * 100}%`,
            height: `${marqueeRect[3] * 100}%`,
          }}
          className="pointer-events-none absolute rounded-sm border border-amber-400/85 bg-amber-400/15"
        />
      )}

      {/* Cursor-style floating action pill */}
      {builtSelection && anchorBbox && !isDragging && (
        <div
          onPointerDown={(e) => e.stopPropagation()}
          onMouseDown={(e) => e.stopPropagation()}
          onTouchStart={(e) => e.stopPropagation()}
          style={{
            left: `${clamp(anchorBbox[0] + anchorBbox[2] * 0.5, 0.22, 0.78) * 100}%`,
            top: placeBelow
              ? `${(anchorBbox[1] + anchorBbox[3]) * 100}%`
              : `${anchorBbox[1] * 100}%`,
            transform: placeBelow
              ? `translate(-50%, 8px) scale(${uiScale})`
              : `translate(-50%, calc(-100% - 8px)) scale(${uiScale})`,
            transformOrigin: placeBelow ? "top center" : "bottom center",
          }}
          className="rfb-selection-pill pointer-events-auto absolute z-30 flex items-center gap-1 whitespace-nowrap rounded-full border border-stand-border bg-stand-surface/95 px-2 py-1 text-[11px] text-stand-ivory shadow-xl backdrop-blur-md"
        >
          <span className="max-w-[160px] truncate px-1 font-medium text-stand-ivory">
            {builtSelection.label}
          </span>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onAttachSelection(builtSelection);
              clearSelection();
            }}
            className="inline-flex items-center gap-1 rounded-full bg-stand-elevated px-2 py-0.5 text-[11px] font-medium text-stand-ivory transition hover:bg-stand-amber/20 hover:text-stand-amber"
          >
            <MessageSquarePlus className="h-3 w-3" />
            <span>+ Chat</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onElaborateSelection(builtSelection);
              clearSelection();
            }}
            className="inline-flex items-center gap-1 rounded-full bg-stand-amber px-2 py-0.5 text-[11px] font-semibold text-stand-bg transition hover:bg-stand-amber/90"
          >
            <Sparkles className="h-3 w-3" />
            <span>Elaborate</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              clearSelection();
            }}
            title="Clear selection"
            className="flex h-5 w-5 items-center justify-center rounded-full text-stand-muted transition hover:bg-stand-elevated hover:text-stand-ivory"
          >
            <X className="h-3 w-3" />
          </button>
        </div>
      )}
    </div>
  );
}
