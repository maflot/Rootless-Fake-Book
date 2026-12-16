import { useState } from "react";
import { Mic, Music, Send, Square, X } from "lucide-react";
import type { ScoreSelection, VoiceCapabilities, VoiceInputAdapter } from "../types/rfb";

interface ChatInputProps {
  disabled: boolean;
  streaming: boolean;
  voiceCapabilities: VoiceCapabilities | null;
  voiceAdapter?: VoiceInputAdapter;
  pendingSelections?: ScoreSelection[];
  onRemoveSelection?: (selId: string) => void;
  inputRef?: React.RefObject<HTMLTextAreaElement>;
  onSend: (text: string) => void;
  onStop: () => void;
}

function formatSelectionChip(sel: ScoreSelection): string {
  if (sel.label && sel.view_title && !sel.label.includes(sel.view_title)) {
    const parts = sel.label.split(" · ");
    if (parts.length >= 2) {
      return `${parts[0]} · ${sel.view_title} · ${parts.slice(1).join(" · ")}`;
    }
  }
  if (sel.label) return sel.label;
  const title = sel.piece_title || "Score";
  if (sel.bar_start === null) return `${title} · p.${sel.page}`;
  const end = sel.bar_end ?? sel.bar_start;
  const barLabel = sel.bar_start === end ? `Bar ${sel.bar_start}` : `Bars ${sel.bar_start}–${end}`;
  return sel.view_title ? `${title} · ${sel.view_title} · ${barLabel}` : `${title} · ${barLabel}`;
}

export function ChatInput({
  disabled,
  streaming,
  voiceCapabilities,
  voiceAdapter,
  pendingSelections = [],
  onRemoveSelection,
  inputRef,
  onSend,
  onStop,
}: ChatInputProps) {
  const [draft, setDraft] = useState("");
  const voiceEnabled = Boolean(voiceCapabilities?.voice_enabled && voiceAdapter?.isSupported);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const raw = draft.trim();
    if ((!raw && pendingSelections.length === 0) || disabled || streaming) return;
    setDraft("");
    onSend(raw || "Explain the selected passage: harmony, voicings, and voice leading.");
  };

  const handleMicClick = async () => {
    if (!voiceEnabled || !voiceAdapter) return;
    if (voiceAdapter.isRecording) {
      const transcript = await voiceAdapter.stopRecording();
      if (transcript.trim()) {
        setDraft((prev) => (prev ? `${prev} ${transcript}` : transcript));
      }
    } else {
      await voiceAdapter.startRecording();
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="border-t border-stand-border/80 bg-stand-surface/60 px-2.5 py-2"
    >
      {pendingSelections.length > 0 && (
        <div className="mb-1.5 flex flex-wrap gap-1">
          {pendingSelections.map((sel, idx) => (
            <span
              key={sel.id ?? `psel-${idx}`}
              className="inline-flex max-w-full items-center gap-1 rounded-full border border-stand-amber/40 bg-stand-amber/15 px-2 py-0.5 text-[11px] font-medium text-stand-amber"
            >
              <Music className="h-2.5 w-2.5 shrink-0" />
              <span className="truncate">{formatSelectionChip(sel)}</span>
              {onRemoveSelection && sel.id && (
                <button
                  type="button"
                  onClick={() => onRemoveSelection(sel.id!)}
                  title="Remove reference"
                  className="ml-0.5 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full hover:bg-stand-amber/30"
                >
                  <X className="h-2.5 w-2.5" />
                </button>
              )}
            </span>
          ))}
        </div>
      )}

      <div className="flex items-center gap-1.5">
        {voiceEnabled && (
          <button
            type="button"
            onClick={() => void handleMicClick()}
            title={voiceAdapter?.isRecording ? "Stop recording" : "Speak question"}
            className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition ${
              voiceAdapter?.isRecording
                ? "border-red-500 bg-red-500/20 text-red-400"
                : "border-stand-border bg-stand-elevated text-stand-ivory hover:border-stand-amber"
            }`}
          >
            <Mic className="h-4 w-4" />
          </button>
        )}

        <textarea
          ref={inputRef}
          rows={1}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSubmit();
            }
          }}
          placeholder="Ask or generate a sheet..."
          disabled={disabled}
          className="max-h-28 min-h-[36px] flex-1 resize-none rounded-lg border border-stand-border bg-stand-bg px-2.5 py-2 text-xs text-stand-ivory placeholder:text-stand-muted/60 focus:border-stand-amber focus:outline-none disabled:opacity-50"
        />

        {streaming ? (
          <button
            type="button"
            onClick={onStop}
            title="Stop"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-red-500/80 text-white hover:bg-red-500"
          >
            <Square className="h-3.5 w-3.5 fill-current" />
          </button>
        ) : (
          <button
            type="submit"
            disabled={disabled || (!draft.trim() && pendingSelections.length === 0)}
            title="Send"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-stand-amber text-stand-bg transition hover:bg-stand-amber/90 disabled:opacity-35"
          >
            <Send className="h-4 w-4" />
          </button>
        )}
      </div>
    </form>
  );
}
