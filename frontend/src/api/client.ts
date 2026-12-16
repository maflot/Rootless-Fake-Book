import type {
  CatalogResponse,
  ContextMode,
  GeneratedSheetInfo,
  PieceFullDetail,
  ProvidersResponse,
  RegionsDocument,
  RenderResult,
  ResponseStyle,
  ScoreSelection,
  VoiceCapabilities,
} from "../types/rfb";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let message = `${resp.status} ${resp.statusText}`;
    try {
      const body = await resp.json();
      if (body && typeof body.detail === "string") {
        message = body.detail;
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(message);
  }
  return (await resp.json()) as T;
}

export const api = {
  getCatalog: () => fetchJson<CatalogResponse>("/api/catalog"),
  refreshLibrary: () => fetchJson<CatalogResponse>("/api/library/refresh", { method: "POST" }),
  getPiece: (pieceId: string) =>
    fetchJson<PieceFullDetail>(`/api/pieces/${encodeURIComponent(pieceId)}`),
  renderPiece: (pieceId: string) =>
    fetchJson<RenderResult>(`/api/pieces/${encodeURIComponent(pieceId)}/render`, {
      method: "POST",
    }),
  getPieceRegions: (pieceId: string, sha?: string) =>
    fetchJson<RegionsDocument>(
      `/api/pieces/${encodeURIComponent(pieceId)}/regions${
        sha ? `?v=${encodeURIComponent(sha)}` : ""
      }`
    ),
  listGenerated: () => fetchJson<GeneratedSheetInfo[]>("/api/generated"),
  getGeneratedRegions: (sheetId: string) =>
    fetchJson<RegionsDocument>(`/api/generated/${encodeURIComponent(sheetId)}/regions`),
  saveGenerated: (
    sheetId: string,
    payload: { destination?: string; filename?: string; append_to_piece_id?: string } = {}
  ) =>
    fetchJson<{ ok: boolean; saved_path: string; piece_id: string; appended: boolean }>(
      `/api/generated/${encodeURIComponent(sheetId)}/save`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ destination: "practice", ...payload }),
      }
    ),
  getProviders: () => fetchJson<ProvidersResponse>("/api/providers"),
  selectProvider: (payload: {
    provider: string;
    model?: string;
    agent?: string;
    auth_source?: string;
    base_url?: string;
    api_key?: string;
    persist?: boolean;
  }) =>
    fetchJson<ProvidersResponse>("/api/providers/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getVoiceCapabilities: () => fetchJson<VoiceCapabilities>("/api/voice/capabilities"),
  getPdfUrl: (pieceId: string) => `/api/pieces/${encodeURIComponent(pieceId)}/pdf`,
};

export function subscribeEvents(handlers: {
  onSheetRendered?: (sheet: GeneratedSheetInfo) => void;
  onLibraryUpdated?: (payload: { piece_id?: string; saved_path?: string }) => void;
}): () => void {
  const es = new EventSource("/api/events");

  es.addEventListener("sheet_rendered", (ev) => {
    try {
      const sheet = JSON.parse((ev as MessageEvent).data) as GeneratedSheetInfo;
      handlers.onSheetRendered?.(sheet);
    } catch {
      // ignore malformed event payload
    }
  });

  es.addEventListener("library_updated", (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent).data) as {
        piece_id?: string;
        saved_path?: string;
      };
      handlers.onLibraryUpdated?.(data);
    } catch {
      handlers.onLibraryUpdated?.({});
    }
  });

  return () => {
    es.close();
  };
}

export interface ChatStreamCallbacks {
  onMeta?: (meta: { provider: string; model: string; context_mode: ContextMode }) => void;
  onDelta: (text: string) => void;
  onSheetRendered?: (sheet: GeneratedSheetInfo) => void;
  onDone?: () => void;
  onError?: (message: string) => void;
}

export interface ImportStatusEvent {
  stage: "transcribing" | "compiling" | "fixing" | string;
  import_id?: string;
  source_image_url?: string;
  attempt?: number;
  max_attempts?: number;
  errors?: string;
  message?: string;
}

export interface ImportStreamCallbacks {
  onStatus?: (status: ImportStatusEvent) => void;
  onReady: (sheet: GeneratedSheetInfo) => void;
  onError?: (message: string) => void;
}

async function consumeSseResponse(
  resp: Response,
  onEvent: (eventName: string, parsed: Record<string, unknown>) => void
): Promise<void> {
  if (!resp.ok || !resp.body) {
    let errText = `${resp.status} ${resp.statusText}`;
    try {
      const data = await resp.json();
      if (data?.detail) errText = String(data.detail);
    } catch {
      // ignore non-json error body
    }
    throw new Error(errText);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const processBlock = (block: string) => {
    const lines = block.split("\n");
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    try {
      const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
      onEvent(eventName, parsed);
    } catch {
      // ignore malformed JSON chunks
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 2);
      if (block) {
        processBlock(block);
      }
    }
  }
  if (buffer.trim()) {
    processBlock(buffer.trim());
  }
}

export async function streamTutorChat(
  payload: {
    messages: Array<{ role: "user" | "assistant"; content: string }>;
    piece_id: string | null;
    active_view_index: number | null;
    active_generated_sheet_id?: string | null;
    context_mode: ContextMode;
    response_style: ResponseStyle;
    selections?: ScoreSelection[];
    provider?: string;
    agent?: string;
    model?: string;
  },
  callbacks: ChatStreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const resp = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });

  await consumeSseResponse(resp, (eventName, parsed) => {
    if (eventName === "meta") {
      callbacks.onMeta?.({
        provider: String(parsed.provider ?? ""),
        model: String(parsed.model ?? ""),
        context_mode: (parsed.context_mode as ContextMode) ?? "off",
      });
    } else if (eventName === "delta") {
      if (typeof parsed.text === "string") {
        callbacks.onDelta(parsed.text);
      }
    } else if (eventName === "sheet_rendered") {
      callbacks.onSheetRendered?.(parsed as unknown as GeneratedSheetInfo);
    } else if (eventName === "error") {
      callbacks.onError?.(String(parsed.message ?? "Unknown streaming error"));
    } else if (eventName === "done") {
      callbacks.onDone?.();
    }
  });
}

export async function importLeadSheetImage(
  formData: FormData,
  callbacks: ImportStreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const resp = await fetch("/api/import/image", {
    method: "POST",
    body: formData,
    signal,
  });

  await consumeSseResponse(resp, (eventName, parsed) => {
    if (eventName === "status") {
      callbacks.onStatus?.(parsed as unknown as ImportStatusEvent);
    } else if (eventName === "ready") {
      callbacks.onReady(parsed as unknown as GeneratedSheetInfo);
    } else if (eventName === "error") {
      callbacks.onError?.(String(parsed.message ?? "Lead sheet import failed"));
    }
  });
}
