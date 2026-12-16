import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, RefreshCw, X, XCircle } from "lucide-react";
import type { ProviderEntry, ProvidersResponse, ResponseStyle } from "../types/rfb";

interface SettingsModalProps {
  open: boolean;
  providers: ProvidersResponse | null;
  responseStyle: ResponseStyle;
  onChangeResponseStyle: (style: ResponseStyle) => void;
  onClose: () => void;
  onRefreshProviders: () => Promise<void>;
  onSaveSelection: (payload: {
    provider: string;
    model?: string;
    agent?: string;
    auth_source?: string;
    base_url?: string;
    api_key?: string;
    persist?: boolean;
  }) => Promise<void>;
}

export function SettingsModal({
  open,
  providers,
  responseStyle,
  onChangeResponseStyle,
  onClose,
  onRefreshProviders,
  onSaveSelection,
}: SettingsModalProps) {
  const [selectedProvider, setSelectedProvider] = useState<string>("agy");
  const [agyModel, setAgyModel] = useState("");
  const [oauthpyAgent, setOauthpyAgent] = useState("agy");
  const [oauthpyAuthSource, setOauthpyAuthSource] = useState("auto");
  const [oauthpyModel, setOauthpyModel] = useState("");
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState("http://localhost:11434/v1");
  const [openaiApiKey, setOpenaiApiKey] = useState("");
  const [openaiModel, setOpenaiModel] = useState("");
  const [saving, setSaving] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!providers) return;
    setSelectedProvider(providers.active_provider || "agy");
    for (const p of providers.providers) {
      if (p.id === "agy") {
        const validIds = new Set((p.models ?? []).map((m) => m.id));
        const cur = p.current_model || "";
        if (cur && validIds.size > 0 && !validIds.has(cur)) {
          setAgyModel("");
        } else {
          setAgyModel(cur);
        }
      } else if (p.id === "oauthpy") {
        setOauthpyAgent(p.current_agent || "agy");
        setOauthpyAuthSource(String(p.config?.auth_source || "auto"));
        setOauthpyModel(p.current_model || "");
      } else if (p.id === "openai_compat") {
        setOpenaiBaseUrl(String(p.config?.base_url || "http://localhost:11434/v1"));
        setOpenaiModel(p.current_model || "");
      }
    }
  }, [providers, open]);

  if (!open) return null;

  const entryMap: Record<string, ProviderEntry> = {};
  for (const p of providers?.providers ?? []) {
    entryMap[p.id] = p;
  }

  const handleSave = async () => {
    setSaving(true);
    setErrorMsg(null);
    try {
      if (selectedProvider === "agy") {
        await onSaveSelection({ provider: "agy", model: agyModel, persist: true });
      } else if (selectedProvider === "oauthpy") {
        await onSaveSelection({
          provider: "oauthpy",
          agent: oauthpyAgent,
          auth_source: oauthpyAuthSource,
          model: oauthpyModel,
          persist: true,
        });
      } else {
        await onSaveSelection({
          provider: "openai_compat",
          base_url: openaiBaseUrl,
          api_key: openaiApiKey || undefined,
          model: openaiModel,
          persist: true,
        });
      }
      onClose();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update provider settings");
    } finally {
      setSaving(false);
    }
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefreshProviders();
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-stand-border bg-stand-surface shadow-2xl">
        <div className="flex items-center justify-between border-b border-stand-border px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-stand-ivory">
              AI Music Tutor Settings
            </h2>
            <p className="text-[11px] text-stand-muted">
              Select provider, model, and response style.
            </p>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleRefresh}
              disabled={refreshing}
              title="Re-check provider health"
              className="flex h-8 w-8 items-center justify-center rounded-md text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
            >
              <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="flex h-8 w-8 items-center justify-center rounded-md text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {errorMsg && (
            <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
              {errorMsg}
            </div>
          )}

          {/* Response Style (Brief vs Detailed vs Spoken) */}
          <div className="flex items-center justify-between gap-2 rounded-xl border border-stand-border bg-stand-bg/60 px-3 py-2.5">
            <div>
              <div className="text-xs font-semibold text-stand-ivory">Response Style</div>
              <div className="text-[11px] text-stand-muted">
                Brief keeps answers compact at the piano; Spoken formats 2–3 plain sentences.
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1 rounded-lg border border-stand-border bg-stand-surface p-0.5">
              {(
                [
                  ["brief", "Brief"],
                  ["detailed", "Detailed"],
                  ["spoken", "Spoken"],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => onChangeResponseStyle(val)}
                  className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                    responseStyle === val
                      ? "bg-stand-amber text-stand-bg"
                      : "text-stand-muted hover:text-stand-ivory"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {(["agy", "oauthpy", "openai_compat"] as const).map((pid) => {
            const p = entryMap[pid];
            const isSelected = selectedProvider === pid;
            const available = Boolean(p?.health.available);

            return (
              <div
                key={pid}
                onClick={() => setSelectedProvider(pid)}
                className={`cursor-pointer rounded-xl border p-3 transition ${
                  isSelected
                    ? "border-stand-amber bg-stand-amber/10"
                    : "border-stand-border bg-stand-bg/60 hover:border-stand-border/90"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <input
                      type="radio"
                      name="provider"
                      checked={isSelected}
                      onChange={() => setSelectedProvider(pid)}
                      className="accent-[#e5a944]"
                    />
                    <div>
                      <div className="text-xs font-semibold text-stand-ivory">
                        {p?.label || pid}
                      </div>
                      <div className="mt-0.5 text-[11px] text-stand-muted">
                        {p?.health.detail || "Checking status..."}
                      </div>
                    </div>
                  </div>

                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      available
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {available ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : (
                      <XCircle className="h-3 w-3" />
                    )}
                    {p?.health.status || "unknown"}
                  </span>
                </div>

                {isSelected && pid === "agy" && (
                  <div className="mt-3 space-y-2 border-t border-stand-border/60 pt-3">
                    <label className="block text-[11px] font-medium text-stand-muted">
                      Model
                    </label>
                    <select
                      value={agyModel}
                      onChange={(e) => setAgyModel(e.target.value)}
                      className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                    >
                      {(() => {
                        const models = p?.models ?? [];
                        const hasDefault = models.some((m) => m.id === "");
                        const list = hasDefault
                          ? models
                          : [{ id: "", label: "Auto (agy default)" }, ...models];
                        return list.map((m) => (
                          <option key={m.id || "__default__"} value={m.id}>
                            {m.id ? `${m.label} (${m.id})` : m.label}
                          </option>
                        ));
                      })()}
                    </select>
                    <p className="text-[10px] text-stand-muted">
                      Runs headless in an isolated read-only directory with only rfb-mcp tools enabled.
                    </p>
                  </div>
                )}

                {isSelected && pid === "oauthpy" && (
                  <div className="mt-3 grid grid-cols-1 gap-2 border-t border-stand-border/60 pt-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-stand-muted">
                        Agent
                      </label>
                      <select
                        value={oauthpyAgent}
                        onChange={(e) => setOauthpyAgent(e.target.value)}
                        className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                      >
                        {Array.from(
                          new Set(["agy", ...(p?.supported_agents ?? ["claude", "codex", "gemini"])])
                        ).map((ag) => (
                          <option key={ag} value={ag}>
                            {ag}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-stand-muted">
                        Auth Source
                      </label>
                      <select
                        value={oauthpyAuthSource}
                        onChange={(e) => setOauthpyAuthSource(e.target.value)}
                        className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                      >
                        <option value="auto">auto</option>
                        <option value="oauthpy">oauthpy</option>
                        <option value="external">external</option>
                      </select>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-[11px] font-medium text-stand-muted">
                        Model Override (optional)
                      </label>
                      <input
                        type="text"
                        value={oauthpyModel}
                        onChange={(e) => setOauthpyModel(e.target.value)}
                        placeholder="Leave blank for agent default"
                        className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                      />
                    </div>
                  </div>
                )}

                {isSelected && pid === "openai_compat" && (
                  <div className="mt-3 space-y-2 border-t border-stand-border/60 pt-3">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-stand-muted">
                        Base URL (LM Studio, Ollama, vLLM, OpenAI)
                      </label>
                      <input
                        type="text"
                        value={openaiBaseUrl}
                        onChange={(e) => setOpenaiBaseUrl(e.target.value)}
                        placeholder="http://localhost:11434/v1"
                        className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                      />
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-stand-muted">
                          Model ID
                        </label>
                        <input
                          type="text"
                          list="openai-compat-models"
                          value={openaiModel}
                          onChange={(e) => setOpenaiModel(e.target.value)}
                          placeholder="Auto-detect or enter model ID"
                          className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                        />
                        <datalist id="openai-compat-models">
                          {(p?.models ?? []).map((m) => (
                            <option key={m.id} value={m.id} />
                          ))}
                        </datalist>
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-stand-muted">
                          API Key (optional)
                        </label>
                        <input
                          type="password"
                          value={openaiApiKey}
                          onChange={(e) => setOpenaiApiKey(e.target.value)}
                          placeholder={p?.config?.has_api_key ? "•••••••• (saved)" : "Optional"}
                          className="w-full rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none"
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-stand-border px-4 py-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-stand-border px-3 py-1.5 text-xs font-medium text-stand-muted hover:text-stand-ivory"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-stand-amber px-4 py-1.5 text-xs font-semibold text-stand-bg hover:bg-stand-amber/90 disabled:opacity-50"
          >
            {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Save & Activate
          </button>
        </div>
      </div>
    </div>
  );
}
