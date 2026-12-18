import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import {
  Crosshair,
  MessageSquare,
  Music2,
  PanelLeft,
  PanelLeftClose,
  Trash2,
  X,
} from "lucide-react";
import { api, streamTutorChat, subscribeEvents } from "./api/client";
import { ImportModal } from "./components/ImportModal";
import { LibrarySidebar } from "./components/LibrarySidebar";
import { Pane3Slot, type Pane3Mode } from "./components/Pane3Slot";
import { ScorePane } from "./components/ScorePane";
import { SettingsModal } from "./components/SettingsModal";
import { TutorChat } from "./components/TutorChat";
import type {
  CatalogResponse,
  ChatMessage,
  ContextMode,
  GeneratedSheetInfo,
  PieceFullDetail,
  ProvidersResponse,
  RegionsDocument,
  RenderResult,
  ResponseStyle,
  ScoreSelection,
  VoiceCapabilities,
} from "./types/rfb";

type SplitLayout = 1 | 2 | 3;

function loadSavedResponseStyle(): ResponseStyle {
  try {
    const raw = (window.localStorage.getItem("rfb.responseStyle") || "").toLowerCase();
    if (raw === "detailed" || raw === "standard") return "detailed";
    if (raw === "spoken" || raw === "concise_spoken") return "spoken";
  } catch {
    // ignore storage access issues
  }
  return "brief";
}

function sanitizeProvidersState(provs: ProvidersResponse): ProvidersResponse {
  try {
    const activeEntry = provs.providers.find(
      (p) => p.id === (provs.active_provider || "agy")
    );
    const agyEntry = provs.providers.find((p) => p.id === "agy");
    const activeValid = new Set((activeEntry?.models ?? []).map((m) => m.id));
    const agyValid = new Set((agyEntry?.models ?? []).map((m) => m.id));

    for (const key of ["rfb.selectedModel", "rfb_model"]) {
      const val = window.localStorage.getItem(key);
      if (val && activeValid.size > 0 && !activeValid.has(val)) {
        window.localStorage.removeItem(key);
      }
    }
    const agyVal = window.localStorage.getItem("rfb.agyModel");
    if (agyVal && agyValid.size > 0 && !agyValid.has(agyVal)) {
      window.localStorage.removeItem("rfb.agyModel");
    }
  } catch {
    // Ignore restricted localStorage environments
  }

  return {
    ...provs,
    providers: provs.providers.map((p) => {
      if (!p.current_model || !p.models || p.models.length === 0) return p;
      const valid = new Set(p.models.map((m) => m.id));
      return valid.has(p.current_model) ? p : { ...p, current_model: "" };
    }),
  };
}

export function App() {
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [refreshingLibrary, setRefreshingLibrary] = useState(false);

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [layout, setLayout] = useState<SplitLayout>(3);
  const [pane3Mode, setPane3Mode] = useState<Pane3Mode>("tutor");
  const [tutorDrawerOpen, setTutorDrawerOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [selectedPieceId, setSelectedPieceId] = useState<string | null>(null);
  const [pieceDetails, setPieceDetails] = useState<Record<string, PieceFullDetail>>({});
  const [renders, setRenders] = useState<Record<string, RenderResult>>({});
  const [renderLoadingIds, setRenderLoadingIds] = useState<Record<string, boolean>>({});
  const [renderErrors, setRenderErrors] = useState<Record<string, string>>({});

  // Pane 1 (pinned Lead Sheet by default) & Pane 2 (Companion views)
  const [pane1Pinned, setPane1Pinned] = useState(true);
  const [pane1View, setPane1View] = useState(0);
  const [pane1SubPage, setPane1SubPage] = useState(0);
  const [pane2View, setPane2View] = useState(1);
  const [pane2SubPage, setPane2SubPage] = useState(0);

  // Generated scratch sheets (from rfb-mcp)
  const [generatedSheets, setGeneratedSheets] = useState<GeneratedSheetInfo[]>([]);
  const [pane1GeneratedId, setPane1GeneratedId] = useState<string | null>(null);
  const [pane2GeneratedId, setPane2GeneratedId] = useState<string | null>(null);
  const [pane3GeneratedId, setPane3GeneratedId] = useState<string | null>(null);
  const [pane1SourceImageUrl, setPane1SourceImageUrl] = useState<string | null>(null);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [importDroppedFile, setImportDroppedFile] = useState<File | null>(null);

  // Hover & section selection state
  const [selectMode, setSelectMode] = useState(false);
  const [shiftHeld, setShiftHeld] = useState(false);
  const selectionActive = selectMode || shiftHeld;
  const [pieceRegions, setPieceRegions] = useState<Record<string, RegionsDocument>>({});
  const [generatedRegions, setGeneratedRegions] = useState<Record<string, RegionsDocument>>({});
  const [pendingSelections, setPendingSelections] = useState<ScoreSelection[]>([]);
  const [flashedSelection, setFlashedSelection] = useState<ScoreSelection | null>(null);
  const flashTimerRef = useRef<number | null>(null);
  const chatInputRef = useRef<HTMLTextAreaElement>(null);

  // Pane 3: either active piece view or pinned global reference sheet
  const [pane3PieceView, setPane3PieceView] = useState(2);
  const [pane3PieceSubPage, setPane3PieceSubPage] = useState(0);
  const [refPieceId, setRefPieceId] = useState<string | null>(null);
  const [refView, setRefView] = useState(0);
  const [refSubPage, setRefSubPage] = useState(0);

  // AI Tutor state
  const [providers, setProviders] = useState<ProvidersResponse | null>(null);
  const [voiceCapabilities, setVoiceCapabilities] = useState<VoiceCapabilities | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [contextMode, setContextMode] = useState<ContextMode>("chords");
  const [responseStyle, setResponseStyle] = useState<ResponseStyle>(() => loadSavedResponseStyle());
  const abortControllerRef = useRef<AbortController | null>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const catalogRef = useRef<CatalogResponse | null>(null);
  catalogRef.current = catalog;
  const selectedPieceIdRef = useRef<string | null>(null);
  selectedPieceIdRef.current = selectedPieceId;
  const loadPieceAndRenderRef = useRef<(pieceId: string, forceRender?: boolean) => Promise<unknown>>(
    async () => undefined
  );

  const upsertGeneratedSheet = useCallback((sheet: GeneratedSheetInfo) => {
    setGeneratedSheets((prev) => {
      const rest = prev.filter((g) => g.sheet_id !== sheet.sheet_id);
      return [sheet, ...rest];
    });
  }, []);

  const loadGeneratedRegions = useCallback(async (sheetId: string) => {
    try {
      const reg = await api.getGeneratedRegions(sheetId);
      setGeneratedRegions((prev) => ({ ...prev, [sheetId]: reg }));
    } catch {
      // ignore missing generated regions
    }
  }, []);

  const loadPieceAndRender = useCallback(
    async (pieceId: string, forceRender = false) => {
      let detail = pieceDetails[pieceId];
      if (!detail || forceRender) {
        detail = await api.getPiece(pieceId);
        setPieceDetails((prev) => ({ ...prev, [pieceId]: detail }));
      }

      if (detail.source_type === "lilypond" && (forceRender || !renders[pieceId])) {
        setRenderLoadingIds((prev) => ({ ...prev, [pieceId]: true }));
        setRenderErrors((prev) => {
          const next = { ...prev };
          delete next[pieceId];
          return next;
        });
        try {
          const res = await api.renderPiece(pieceId);
          setRenders((prev) => ({ ...prev, [pieceId]: res }));
          void api
            .getPieceRegions(pieceId, res.sha256)
            .then((reg) => setPieceRegions((prev) => ({ ...prev, [pieceId]: reg })))
            .catch(() => {});
        } catch (err) {
          const msg = err instanceof Error ? err.message : "LilyPond compilation failed";
          setRenderErrors((prev) => ({ ...prev, [pieceId]: msg }));
        } finally {
          setRenderLoadingIds((prev) => ({ ...prev, [pieceId]: false }));
        }
      }
      return detail;
    },
    [pieceDetails, renders]
  );
  loadPieceAndRenderRef.current = loadPieceAndRender;

  const openGeneratedSheetInPane = useCallback(
    (sheet: GeneratedSheetInfo, targetPane?: number) => {
      upsertGeneratedSheet(sheet);
      void loadGeneratedRegions(sheet.sheet_id);
      const pane = targetPane ?? sheet.open_in_pane ?? 2;
      if (pane === 1) {
        setPane1Pinned(false);
        setPane1SourceImageUrl(null);
        setPane1GeneratedId(sheet.sheet_id);
        setPane1SubPage(0);
      } else if (pane === 3) {
        setLayout(3);
        setPane3Mode("piece");
        setPane3GeneratedId(sheet.sheet_id);
        setPane3PieceSubPage(0);
      } else {
        setLayout((cur) => (cur === 1 ? 2 : cur));
        setPane2GeneratedId(sheet.sheet_id);
        setPane2SubPage(0);
        const baseId = sheet.base_piece_id ? sheet.base_piece_id.replace("/", "__") : null;
        const hasBase = Boolean(
          baseId && catalogRef.current?.pieces.some((p) => p.id === baseId)
        );
        if (baseId && hasBase && baseId !== selectedPieceIdRef.current) {
          setSelectedPieceId(baseId);
          setPane1View(0);
          setPane1SubPage(0);
          setPane1GeneratedId(null);
          setPane1SourceImageUrl(null);
          void loadPieceAndRenderRef.current(baseId);
        }
      }
    },
    [upsertGeneratedSheet, loadGeneratedRegions]
  );

  const handleSelectPiece = useCallback(
    async (pieceId: string) => {
      setSelectedPieceId(pieceId);
      setPane1View(0);
      setPane1SubPage(0);
      setPane2SubPage(0);
      setPane3PieceSubPage(0);
      setPane1GeneratedId(null);
      setPane2GeneratedId(null);
      setPane3GeneratedId(null);
      setPane1SourceImageUrl(null);

      const summary = catalog?.pieces.find((p) => p.id === pieceId);
      const count = summary?.view_count ?? 1;
      setPane2View(count > 1 ? 1 : 0);
      setPane3PieceView(count > 2 ? 2 : count > 1 ? 1 : 0);

      await loadPieceAndRender(pieceId);
    },
    [catalog, loadPieceAndRender]
  );

  const handleSelectRefPiece = useCallback(
    async (pieceId: string) => {
      setRefPieceId(pieceId);
      setRefView(0);
      setRefSubPage(0);
      await loadPieceAndRender(pieceId);
    },
    [loadPieceAndRender]
  );

  const handlePinReferencePiece = useCallback(
    async (pieceId: string) => {
      setLayout(3);
      setPane3Mode("reference");
      await handleSelectRefPiece(pieceId);
    },
    [handleSelectRefPiece]
  );

  const handleSaveGeneratedSheet = useCallback(
    async (sheetId: string) => {
      const sheet = generatedSheets.find((g) => g.sheet_id === sheetId);
      const dest =
        sheet?.chapter && sheet.chapter !== "practice" ? `songs/${sheet.chapter}` : "practice";
      const res = await api.saveGenerated(sheetId, { destination: dest });
      setGeneratedSheets((prev) =>
        prev.map((g) => (g.sheet_id === sheetId ? { ...g, saved_to: res.saved_path } : g))
      );
      const cat = await api.getCatalog();
      setCatalog(cat);
    },
    [generatedSheets]
  );

  const handleImportedSheet = useCallback(
    (sheet: GeneratedSheetInfo) => {
      upsertGeneratedSheet(sheet);
      void loadGeneratedRegions(sheet.sheet_id);
      setLayout(3);
      setPane3Mode("tutor");
      setPane1Pinned(false);
      setPane1GeneratedId(null);
      setPane1SourceImageUrl(sheet.source_image_url || `/api/generated/${sheet.sheet_id}/source`);
      setPane2GeneratedId(sheet.sheet_id);
      setPane2SubPage(0);
      setSelectMode(true);
    },
    [upsertGeneratedSheet, loadGeneratedRegions]
  );

  // Initial load: catalog, generated sheets, providers, voice capabilities
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [cat, gen, provs, voice] = await Promise.all([
          api.getCatalog(),
          api.listGenerated(),
          api.getProviders(),
          api.getVoiceCapabilities(),
        ]);
        if (!active) return;
        setCatalog(cat);
        setGeneratedSheets(gen);
        setProviders(sanitizeProvidersState(provs));
        setVoiceCapabilities(voice);
        for (const g of gen) {
          void loadGeneratedRegions(g.sheet_id);
        }

        const preferred =
          cat.pieces.find((p) => p.id === "examples__greensleeves_jazz_waltz") ??
          cat.pieces.find((p) => p.id === "examples__ii_v_i_study") ??
          cat.pieces.find((p) => p.chapter === "examples") ??
          cat.pieces.find((p) => p.chapter === "standards") ??
          cat.pieces[0];
        if (preferred) {
          setSelectedPieceId(preferred.id);
          setPane2View(preferred.view_count > 1 ? 1 : 0);
          setPane3PieceView(preferred.view_count > 2 ? 2 : 0);
          void loadPieceAndRender(preferred.id);
        }

        const defaultRef =
          cat.pieces.find((p) => p.chapter === "practice") ??
          cat.pieces.find((p) => p.id === "examples__jazz_blues_etude") ??
          cat.pieces[0];
        if (defaultRef) {
          setRefPieceId(defaultRef.id);
          void loadPieceAndRender(defaultRef.id);
        }
      } finally {
        if (active) setCatalogLoading(false);
      }
    })();

    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Live SSE subscription for external/agent sheet renders and catalog updates
  useEffect(() => {
    return subscribeEvents({
      onSheetRendered: (sheet) => {
        openGeneratedSheetInPane(sheet);
      },
      onLibraryUpdated: async (payload) => {
        const cat = await api.getCatalog();
        setCatalog(cat);
        if (payload.piece_id) {
          void loadPieceAndRender(payload.piece_id, true);
        }
      },
    });
  }, [openGeneratedSheetInPane, loadPieceAndRender]);

  const activePiece = selectedPieceId ? pieceDetails[selectedPieceId] ?? null : null;
  const activeRender = selectedPieceId ? renders[selectedPieceId] ?? null : null;
  const activeRenderLoading = selectedPieceId ? Boolean(renderLoadingIds[selectedPieceId]) : false;
  const activeRenderError = selectedPieceId ? renderErrors[selectedPieceId] ?? null : null;
  const activePieceRegions = selectedPieceId ? pieceRegions[selectedPieceId] ?? null : null;

  const refPiece = refPieceId ? pieceDetails[refPieceId] ?? null : null;
  const refRender = refPieceId ? renders[refPieceId] ?? null : null;
  const refRenderLoading = refPieceId ? Boolean(renderLoadingIds[refPieceId]) : false;
  const refRenderError = refPieceId ? renderErrors[refPieceId] ?? null : null;
  const refPieceRegions = refPieceId ? pieceRegions[refPieceId] ?? null : null;

  // Keyboard shortcuts: Cmd/Ctrl+K search, S select mode, Shift temp-select, [ / ] step Pane 2
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isInput =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.tagName === "SELECT";

      if (e.key === "Shift" && !isInput) {
        setShiftHeld(true);
      }

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSidebarOpen(true);
        setTimeout(() => searchInputRef.current?.focus(), 20);
        return;
      }
      if (isInput) return;

      if (
        e.key.toLowerCase() === "s" &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey &&
        !e.shiftKey
      ) {
        e.preventDefault();
        setSelectMode((v) => !v);
        return;
      }

      if (!activePiece) return;

      const views = activeRender?.views?.length ? activeRender.views : activePiece.views;
      if (e.key === "[" || (e.altKey && e.key === "ArrowLeft")) {
        e.preventDefault();
        if (pane2SubPage > 0) {
          setPane2SubPage((s) => s - 1);
        } else if (pane2View > 0) {
          setPane2View((v) => v - 1);
          setPane2SubPage(0);
        }
      } else if (e.key === "]" || (e.altKey && e.key === "ArrowRight")) {
        e.preventDefault();
        const curPages = views[pane2View]?.page_numbers?.length || 1;
        if (pane2SubPage + 1 < curPages) {
          setPane2SubPage((s) => s + 1);
        } else if (pane2View + 1 < views.length) {
          setPane2View((v) => v + 1);
          setPane2SubPage(0);
        }
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.key === "Shift") setShiftHeld(false);
    };
    const onBlur = () => setShiftHeld(false);

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("blur", onBlur);
    };
  }, [activePiece, activeRender, pane2View, pane2SubPage]);

  const handleRefreshLibrary = async () => {
    setRefreshingLibrary(true);
    try {
      const [cat, gen] = await Promise.all([api.refreshLibrary(), api.listGenerated()]);
      setCatalog(cat);
      setGeneratedSheets(gen);
      setPieceDetails({});
      setRenders({});
      setPieceRegions({});
      setGeneratedRegions({});
      for (const g of gen) {
        void loadGeneratedRegions(g.sheet_id);
      }
      if (selectedPieceId) {
        await loadPieceAndRender(selectedPieceId, true);
      }
    } finally {
      setRefreshingLibrary(false);
    }
  };

  const handleSendMessage = async (userText: string, extraSelections?: ScoreSelection[]) => {
    const combinedSelections = extraSelections
      ? [...pendingSelections, ...extraSelections]
      : [...pendingSelections];
    setPendingSelections([]);

    const userMsg: ChatMessage = {
      id: `${Date.now()}-u`,
      role: "user",
      content: userText,
      selections: combinedSelections.length > 0 ? combinedSelections : undefined,
    };
    const assistantId = `${Date.now()}-a`;
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      sheetCards: [],
    };

    const historyForApi = [...messages, userMsg].map((m) => ({
      role: m.role,
      content: m.content,
    }));

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setStreaming(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      await streamTutorChat(
        {
          messages: historyForApi,
          piece_id: selectedPieceId,
          active_view_index: layout === 1 ? pane1View : pane2View,
          active_generated_sheet_id: pane2GeneratedId || pane1GeneratedId || pane3GeneratedId || null,
          context_mode: contextMode,
          response_style: responseStyle,
          selections: combinedSelections.map((s) => ({
            piece_id: s.piece_id,
            generated_sheet_id: s.generated_sheet_id,
            view_index: s.view_index,
            view_title: s.view_title,
            page: s.page,
            bar_start: s.bar_start,
            bar_end: s.bar_end,
            section: s.section,
            bbox: s.bbox,
            label: s.label,
          })),
        },
        {
          onDelta: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, content: m.content + delta } : m
              )
            );
          },
          onSheetRendered: (sheet) => {
            openGeneratedSheetInPane(sheet);
            setMessages((prev) =>
              prev.map((m) => {
                if (m.id !== assistantId) return m;
                const existing = m.sheetCards ?? [];
                if (existing.some((c) => c.sheet_id === sheet.sheet_id)) return m;
                return { ...m, sheetCards: [...existing, sheet] };
              })
            );
          },
          onError: (errText) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: m.content
                        ? `${m.content}\n\n**Error:** ${errText}`
                        : `**Error:** ${errText}`,
                    }
                  : m
              )
            );
          },
        },
        controller.signal
      );
    } catch (err) {
      if ((err as { name?: string })?.name !== "AbortError") {
        const msg = err instanceof Error ? err.message : "Failed to stream response";
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: `**Error:** ${msg}` } : m
          )
        );
      }
    } finally {
      setStreaming(false);
      abortControllerRef.current = null;
    }
  };

  const handleStopStreaming = () => {
    abortControllerRef.current?.abort();
    setStreaming(false);
  };

  const activeProviderEntry = useMemo(
    () => providers?.providers.find((p) => p.active),
    [providers]
  );

  const ensureTutorVisible = useCallback(
    (focusInput: boolean) => {
      if (layout === 3) {
        if (pane3Mode !== "tutor") setPane3Mode("tutor");
      } else {
        setTutorDrawerOpen(true);
      }
      if (focusInput) {
        setTimeout(() => chatInputRef.current?.focus(), 40);
      }
    },
    [layout, pane3Mode]
  );

  const handleAttachSelection = useCallback(
    (sel: ScoreSelection) => {
      const withId: ScoreSelection = {
        ...sel,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      };
      setPendingSelections((prev) => {
        const dup =
          withId.bar_start !== null &&
          prev.some(
            (s) =>
              s.piece_id === withId.piece_id &&
              s.generated_sheet_id === withId.generated_sheet_id &&
              s.view_index === withId.view_index &&
              s.bar_start === withId.bar_start &&
              s.bar_end === withId.bar_end
          );
        return dup ? prev : [...prev, withId];
      });
      ensureTutorVisible(true);
    },
    [ensureTutorVisible]
  );

  const handleRemoveSelection = useCallback((selId: string) => {
    setPendingSelections((prev) => prev.filter((s) => s.id !== selId));
  }, []);

  const handleElaborateSelection = (sel: ScoreSelection) => {
    ensureTutorVisible(false);
    const tagged: ScoreSelection = {
      ...sel,
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    };
    void handleSendMessage(
      "Give a concise 3-bullet breakdown of the selected bars: 1) Harmonic function, 2) Key voice-leading move, 3) 1-line practice tip.",
      [tagged]
    );
  };

  const handleCreateVoicingSheet = (sheet: GeneratedSheetInfo) => {
    ensureTutorVisible(false);
    void handleSendMessage(
      `Create a companion Rootless Voicing & Practice Sheet for "${sheet.title}" (from sheet_id="${sheet.sheet_id}") using render_sheet with LH roots + RH Type A/B rootless voicings.`
    );
  };

  const openImportWithFile = useCallback((dropped?: File | null) => {
    setImportDroppedFile(dropped ?? null);
    setImportModalOpen(true);
  }, []);

  const handleJumpToSelection = async (sel: ScoreSelection) => {
    if (flashTimerRef.current) {
      window.clearTimeout(flashTimerRef.current);
    }
    setFlashedSelection(sel);
    flashTimerRef.current = window.setTimeout(() => setFlashedSelection(null), 2200);

    if (sel.generated_sheet_id) {
      setLayout((cur) => (cur === 1 ? 2 : cur));
      setPane2GeneratedId(sel.generated_sheet_id);
      setPane2SubPage(Math.max(0, sel.page - 1));
      return;
    }

    if (sel.piece_id) {
      if (sel.piece_id !== selectedPieceId) {
        await handleSelectPiece(sel.piece_id);
      }
      const rData = renders[sel.piece_id];
      const bpPages = rData?.bookpart_pages[sel.view_index];
      const subIdx = bpPages ? Math.max(0, bpPages.indexOf(sel.page)) : 0;
      if (sel.view_index === 0) {
        setPane1GeneratedId(null);
        setPane1View(0);
        setPane1SubPage(subIdx);
      } else {
        setLayout((cur) => (cur === 1 ? 2 : cur));
        setPane2GeneratedId(null);
        setPane2View(sel.view_index);
        setPane2SubPage(subIdx);
      }
    }
  };

  const openTutor = () => {
    if (layout === 3 && pane3Mode === "tutor") {
      setLayout(2);
    } else if (layout === 3) {
      setPane3Mode("tutor");
    } else {
      setTutorDrawerOpen((v) => !v);
    }
  };

  const metaTag = useMemo(() => {
    if (!activePiece) return "";
    return [activePiece.key, activePiece.time_signature].filter(Boolean).join(" · ");
  }, [activePiece]);

  return (
    <div
      onDragOver={(e) => {
        if (e.dataTransfer.types?.includes("Files")) {
          e.preventDefault();
        }
      }}
      onDrop={(e) => {
        const f = e.dataTransfer.files?.[0];
        if (f && (/^image\/(png|jpeg|jpg|webp)$/i.test(f.type) || /\.(png|jpe?g|webp)$/i.test(f.name))) {
          e.preventDefault();
          openImportWithFile(f);
        }
      }}
      className="flex h-screen w-screen flex-col overflow-hidden bg-stand-bg text-stand-ivory"
    >
      {/* Compact 44px Top Bar */}
      <header className="flex h-11 shrink-0 items-center justify-between gap-2 border-b border-stand-border bg-stand-surface px-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            title="Toggle repertoire sidebar (⌘K)"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-stand-ivory transition hover:bg-stand-elevated"
          >
            {sidebarOpen ? (
              <PanelLeftClose className="h-4 w-4 text-stand-amber" />
            ) : (
              <PanelLeft className="h-4 w-4 text-stand-muted" />
            )}
          </button>

          <Music2 className="h-4 w-4 shrink-0 text-stand-amber" />
          {!activePiece ? (
            <span className="text-xs font-semibold text-stand-ivory">rfb</span>
          ) : (
            <div className="flex min-w-0 items-baseline gap-2">
              <span className="truncate text-xs font-semibold text-stand-ivory">
                {activePiece.title}
              </span>
              {metaTag && (
                <span className="hidden shrink-0 text-[11px] text-stand-muted sm:inline">
                  {metaTag}
                </span>
              )}
            </div>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {/* Select bars/sections toggle (or hold Shift) */}
          <button
            type="button"
            onClick={() => setSelectMode((v) => !v)}
            title="Select bars/sections (S · or hold Shift)"
            aria-pressed={selectionActive}
            className={`flex h-7 w-7 items-center justify-center rounded-lg border transition ${
              selectionActive
                ? "border-stand-amber/70 bg-stand-amber/15 text-stand-amber"
                : "border-stand-border bg-stand-bg text-stand-muted hover:text-stand-ivory"
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" />
          </button>

          {/* Compact [1 | 2 | 3] pane toggle */}
          <div className="flex items-center rounded-lg border border-stand-border bg-stand-bg p-0.5">
            {([1, 2, 3] as const).map((count) => (
              <button
                key={count}
                type="button"
                onClick={() => {
                  setLayout(count);
                  if (count === 3) setTutorDrawerOpen(false);
                }}
                title={`${count}-Pane view`}
                className={`h-6 w-6 rounded text-[11px] font-semibold transition ${
                  layout === count
                    ? "bg-stand-amber text-stand-bg"
                    : "text-stand-muted hover:text-stand-ivory"
                }`}
              >
                {count}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={openTutor}
            title="Toggle AI Tutor"
            className={`inline-flex h-7 items-center gap-1 rounded-lg border px-2 text-[11px] font-medium transition ${
              (layout === 3 && pane3Mode === "tutor") || tutorDrawerOpen
                ? "border-stand-amber/70 bg-stand-amber/15 text-stand-amber"
                : "border-stand-border bg-stand-bg text-stand-muted hover:text-stand-ivory"
            }`}
          >
            <MessageSquare className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Tutor</span>
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            title="Provider & tutor settings"
            className="inline-flex h-7 items-center gap-1.5 rounded-lg border border-stand-border bg-stand-bg px-2 text-[11px] text-stand-ivory hover:border-stand-amber"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                activeProviderEntry?.health.available ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            <span>{activeProviderEntry?.id ?? "agy"}</span>
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {sidebarOpen && (
          <div className="absolute inset-y-0 left-0 z-30 w-64 shrink-0 shadow-2xl lg:static lg:z-auto lg:w-60 lg:shadow-none">
            <LibrarySidebar
              chapters={catalog?.chapters ?? []}
              generatedSheets={generatedSheets}
              selectedPieceId={selectedPieceId}
              activeGeneratedId={pane2GeneratedId}
              pinnedRefPieceId={layout === 3 && pane3Mode === "reference" ? refPieceId : null}
              loading={catalogLoading}
              refreshing={refreshingLibrary}
              searchInputRef={searchInputRef}
              onSelectPiece={(id) => {
                void handleSelectPiece(id);
                if (window.innerWidth < 1024) setSidebarOpen(false);
              }}
              onOpenGeneratedSheet={(sheet) => {
                openGeneratedSheetInPane(sheet, 2);
                if (window.innerWidth < 1024) setSidebarOpen(false);
              }}
              onSaveGeneratedSheet={handleSaveGeneratedSheet}
              onPinReferencePiece={(id) => {
                void handlePinReferencePiece(id);
                if (window.innerWidth < 1024) setSidebarOpen(false);
              }}
              onRefresh={() => void handleRefreshLibrary()}
              onOpenImport={() => openImportWithFile(null)}
              onDropImageFile={(f) => openImportWithFile(f)}
              onCloseMobile={() => setSidebarOpen(false)}
            />
          </div>
        )}

        <main className="min-w-0 flex-1 overflow-hidden">
          <PanelGroup direction="horizontal" className="h-full w-full">
            <Panel
              id="pane-1"
              order={1}
              defaultSize={layout === 1 ? 100 : layout === 2 ? 48 : 36}
              minSize={20}
            >
              <ScorePane
                piece={activePiece}
                renderData={activeRender}
                renderLoading={activeRenderLoading}
                renderError={activeRenderError}
                viewIndex={pane1Pinned && !pane1GeneratedId ? 0 : pane1View}
                subPageIndex={pane1SubPage}
                pinned={pane1Pinned}
                showPinToggle
                generatedSheets={generatedSheets}
                activeGeneratedId={pane1GeneratedId}
                onSelectGenerated={setPane1GeneratedId}
                onSaveGenerated={handleSaveGeneratedSheet}
                onTogglePin={() => {
                  setPane1Pinned((p) => !p);
                  setPane1GeneratedId(null);
                  setPane1View(0);
                  setPane1SubPage(0);
                }}
                onChangeView={(idx, sub = 0) => {
                  if (pane1Pinned && idx !== 0) {
                    setPane1Pinned(false);
                  }
                  setPane1View(idx);
                  setPane1SubPage(sub);
                }}
                onRetryRender={() => {
                  if (selectedPieceId) void loadPieceAndRender(selectedPieceId, true);
                }}
                regions={pane1GeneratedId ? generatedRegions[pane1GeneratedId] ?? null : activePieceRegions}
                selectionActive={selectionActive}
                flashedSelection={flashedSelection}
                onAttachSelection={handleAttachSelection}
                onElaborateSelection={handleElaborateSelection}
                sourceImageUrl={pane1SourceImageUrl}
                onCloseSourceImage={() => setPane1SourceImageUrl(null)}
              />
            </Panel>

            {layout >= 2 && (
              <>
                <PanelResizeHandle className="w-1 bg-stand-border/70 transition hover:bg-stand-amber/70" />
                <Panel
                  id="pane-2"
                  order={2}
                  defaultSize={layout === 2 ? 52 : 36}
                  minSize={20}
                >
                  <ScorePane
                    piece={activePiece}
                    renderData={activeRender}
                    renderLoading={activeRenderLoading}
                    renderError={activeRenderError}
                    viewIndex={pane2View}
                    subPageIndex={pane2SubPage}
                    generatedSheets={generatedSheets}
                    activeGeneratedId={pane2GeneratedId}
                    onSelectGenerated={(id) => {
                      if (!id) {
                        setPane2GeneratedId(null);
                        return;
                      }
                      const found = generatedSheets.find((g) => g.sheet_id === id);
                      if (found) {
                        openGeneratedSheetInPane(found, 2);
                      } else {
                        setPane2GeneratedId(id);
                      }
                    }}
                    onSaveGenerated={handleSaveGeneratedSheet}
                    onChangeView={(idx, sub = 0) => {
                      setPane2View(idx);
                      setPane2SubPage(sub);
                    }}
                    onRetryRender={() => {
                      if (selectedPieceId) void loadPieceAndRender(selectedPieceId, true);
                    }}
                    regions={pane2GeneratedId ? generatedRegions[pane2GeneratedId] ?? null : activePieceRegions}
                    selectionActive={selectionActive}
                    flashedSelection={flashedSelection}
                    onAttachSelection={handleAttachSelection}
                    onElaborateSelection={handleElaborateSelection}
                    onCreateVoicingSheet={handleCreateVoicingSheet}
                  />
                </Panel>
              </>
            )}

            {layout === 3 && (
              <>
                <PanelResizeHandle className="w-1 bg-stand-border/70 transition hover:bg-stand-amber/70" />
                <Panel id="pane-3" order={3} defaultSize={28} minSize={20}>
                  <Pane3Slot
                    mode={pane3Mode}
                    onChangeMode={setPane3Mode}
                    onClosePane={() => setLayout(2)}
                    activePiece={activePiece}
                    activeRender={activeRender}
                    activeRenderLoading={activeRenderLoading}
                    activeRenderError={activeRenderError}
                    pieceViewIndex={pane3PieceView}
                    pieceSubPageIndex={pane3PieceSubPage}
                    onChangePieceView={(idx, sub = 0) => {
                      setPane3PieceView(idx);
                      setPane3PieceSubPage(sub);
                    }}
                    onRetryActiveRender={() => {
                      if (selectedPieceId) void loadPieceAndRender(selectedPieceId, true);
                    }}
                    allPieces={catalog?.pieces ?? []}
                    refPieceId={refPieceId}
                    refPiece={refPiece}
                    refRender={refRender}
                    refRenderLoading={refRenderLoading}
                    refRenderError={refRenderError}
                    refViewIndex={refView}
                    refSubPageIndex={refSubPage}
                    onSelectRefPiece={(id) => void handleSelectRefPiece(id)}
                    onChangeRefView={(idx, sub = 0) => {
                      setRefView(idx);
                      setRefSubPage(sub);
                    }}
                    onRetryRefRender={() => {
                      if (refPieceId) void loadPieceAndRender(refPieceId, true);
                    }}
                    generatedSheets={generatedSheets}
                    pane3GeneratedId={pane3GeneratedId}
                    onSelectPane3Generated={setPane3GeneratedId}
                    onOpenGeneratedInPane2={(sheet) => openGeneratedSheetInPane(sheet, 2)}
                    onSaveGeneratedSheet={handleSaveGeneratedSheet}
                    activeRegions={activePieceRegions}
                    refRegions={refPieceRegions}
                    generatedRegionsMap={generatedRegions}
                    selectionActive={selectionActive}
                    flashedSelection={flashedSelection}
                    pendingSelections={pendingSelections}
                    chatInputRef={chatInputRef}
                    onAttachSelection={handleAttachSelection}
                    onElaborateSelection={handleElaborateSelection}
                    onRemoveSelection={handleRemoveSelection}
                    onJumpToSelection={(sel) => void handleJumpToSelection(sel)}
                    messages={messages}
                    streaming={streaming}
                    contextMode={contextMode}
                    voiceCapabilities={voiceCapabilities}
                    onChangeContextMode={setContextMode}
                    onSendMessage={(txt) => void handleSendMessage(txt)}
                    onStopStreaming={handleStopStreaming}
                    onClearMessages={() => setMessages([])}
                  />
                </Panel>
              </>
            )}
          </PanelGroup>
        </main>

        {/* Slide-over Tutor Drawer for 1-pane and 2-pane modes */}
        {tutorDrawerOpen && layout !== 3 && (
          <div className="absolute inset-y-0 right-0 z-40 flex w-full max-w-sm flex-col border-l border-stand-border bg-stand-bg shadow-2xl">
            <div className="flex h-9 items-center justify-between gap-2 border-b border-stand-border bg-stand-surface px-2.5">
              <div className="flex items-center rounded-md border border-stand-border/80 bg-stand-bg p-0.5">
                {(
                  [
                    ["off", "Off"],
                    ["chords", "Chords"],
                    ["full", "Full"],
                  ] as const
                ).map(([cid, label]) => (
                  <button
                    key={cid}
                    type="button"
                    onClick={() => setContextMode(cid)}
                    className={`rounded px-2 py-0.5 text-[10px] font-medium transition ${
                      contextMode === cid
                        ? "bg-stand-amber/25 text-stand-amber"
                        : "text-stand-muted hover:text-stand-ivory"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-1">
                {messages.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setMessages([])}
                    title="Clear chat"
                    className="flex h-7 w-7 items-center justify-center rounded text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setTutorDrawerOpen(false);
                    setLayout(3);
                    setPane3Mode("tutor");
                  }}
                  className="rounded border border-stand-border px-2 py-0.5 text-[10px] text-stand-muted hover:border-stand-amber hover:text-stand-ivory"
                >
                  Dock
                </button>
                <button
                  type="button"
                  onClick={() => setTutorDrawerOpen(false)}
                  className="flex h-7 w-7 items-center justify-center rounded text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
            <div className="min-h-0 flex-1">
              <TutorChat
                messages={messages}
                streaming={streaming}
                voiceCapabilities={voiceCapabilities}
                generatedSheets={generatedSheets}
                pendingSelections={pendingSelections}
                chatInputRef={chatInputRef}
                onRemoveSelection={handleRemoveSelection}
                onJumpToSelection={(sel) => void handleJumpToSelection(sel)}
                onSendMessage={(txt) => void handleSendMessage(txt)}
                onStopStreaming={handleStopStreaming}
                onOpenGeneratedSheet={(sheet) => openGeneratedSheetInPane(sheet, 2)}
                onSaveGeneratedSheet={handleSaveGeneratedSheet}
              />
            </div>
          </div>
        )}
      </div>

      <SettingsModal
        open={settingsOpen}
        providers={providers}
        responseStyle={responseStyle}
        onChangeResponseStyle={(nextStyle) => {
          setResponseStyle(nextStyle);
          try {
            window.localStorage.setItem("rfb.responseStyle", nextStyle);
          } catch {
            // ignore storage write errors
          }
        }}
        onClose={() => setSettingsOpen(false)}
        onRefreshProviders={async () => {
          const updated = await api.getProviders();
          setProviders(sanitizeProvidersState(updated));
        }}
        onSaveSelection={async (payload) => {
          const updated = sanitizeProvidersState(await api.selectProvider(payload));
          setProviders(updated);
          try {
            if (payload.model) {
              window.localStorage.setItem("rfb.selectedModel", payload.model);
              if (payload.provider === "agy") {
                window.localStorage.setItem("rfb.agyModel", payload.model);
              }
            } else {
              window.localStorage.removeItem("rfb.selectedModel");
              if (payload.provider === "agy") {
                window.localStorage.removeItem("rfb.agyModel");
              }
            }
          } catch {
            // ignore localStorage write errors
          }
        }}
      />

      <ImportModal
        open={importModalOpen}
        initialFile={importDroppedFile}
        onClose={() => {
          setImportModalOpen(false);
          setImportDroppedFile(null);
        }}
        onImported={handleImportedSheet}
      />
    </div>
  );
}

export default App;
