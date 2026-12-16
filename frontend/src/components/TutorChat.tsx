import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { BookmarkCheck, BookmarkPlus, ExternalLink, FileMusic, Music } from "lucide-react";
import type { ChatMessage, GeneratedSheetInfo, ScoreSelection, VoiceCapabilities } from "../types/rfb";
import { ChatInput } from "./ChatInput";

interface TutorChatProps {
  messages: ChatMessage[];
  streaming: boolean;
  voiceCapabilities: VoiceCapabilities | null;
  generatedSheets: GeneratedSheetInfo[];
  pendingSelections?: ScoreSelection[];
  chatInputRef?: React.RefObject<HTMLTextAreaElement>;
  onRemoveSelection?: (selId: string) => void;
  onJumpToSelection?: (sel: ScoreSelection) => void;
  onSendMessage: (text: string) => void;
  onStopStreaming: () => void;
  onOpenGeneratedSheet: (sheet: GeneratedSheetInfo) => void;
  onSaveGeneratedSheet: (sheetId: string) => Promise<void>;
}

const PROMPT_CHIPS: Array<{ label: string; prompt: string }> = [
  {
    label: "Explain changes",
    prompt: "Explain the chord changes, harmonic function, and guide-tone voice leading in this piece.",
  },
  {
    label: "Voicing drill",
    prompt: "Suggest a focused Type A/B rootless voicing drill for this tune.",
  },
  {
    label: "Generate sheet",
    prompt:
      "Generate a clean custom LilyPond voicing practice drill sheet for this piece using render_sheet.",
  },
];

function SheetCard({
  sheet,
  latestState,
  onOpen,
  onSave,
}: {
  sheet: GeneratedSheetInfo;
  latestState?: GeneratedSheetInfo;
  onOpen: () => void;
  onSave: () => Promise<void>;
}) {
  const [saving, setSaving] = useState(false);
  const current = latestState ?? sheet;
  const isSaved = Boolean(current.saved_to);

  const handleSave = async () => {
    if (saving || isSaved) return;
    setSaving(true);
    try {
      await onSave();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mt-2 flex items-center justify-between gap-2 rounded-lg border border-stand-amber/40 bg-stand-bg/90 px-2.5 py-1.5 text-[11px]">
      <div className="flex min-w-0 items-center gap-1.5">
        <FileMusic className="h-3.5 w-3.5 shrink-0 text-stand-amber" />
        <span className="truncate font-medium text-stand-ivory">
          {current.title}
        </span>
        <span className="shrink-0 text-[10px] text-stand-muted">
          · {current.pages}p
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        <button
          type="button"
          onClick={onOpen}
          className="inline-flex items-center gap-1 rounded bg-stand-elevated px-2 py-0.5 text-[10px] font-medium text-stand-ivory hover:bg-stand-amber hover:text-stand-bg"
        >
          <ExternalLink className="h-2.5 w-2.5" />
          Open
        </button>
        <button
          type="button"
          onClick={() => void handleSave()}
          disabled={saving || isSaved}
          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-medium transition ${
            isSaved
              ? "bg-emerald-500/15 text-emerald-300"
              : "bg-stand-amber/20 text-stand-amber hover:bg-stand-amber hover:text-stand-bg"
          }`}
        >
          {isSaved ? (
            <>
              <BookmarkCheck className="h-2.5 w-2.5" />
              Saved
            </>
          ) : (
            <>
              <BookmarkPlus className="h-2.5 w-2.5" />
              Save
            </>
          )}
        </button>
      </div>
    </div>
  );
}

export function TutorChat({
  messages,
  streaming,
  voiceCapabilities,
  generatedSheets,
  pendingSelections = [],
  chatInputRef,
  onRemoveSelection,
  onJumpToSelection,
  onSendMessage,
  onStopStreaming,
  onOpenGeneratedSheet,
  onSaveGeneratedSheet,
}: TutorChatProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-stand-bg">
      <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2">
            <div className="flex flex-wrap justify-center gap-1.5">
              {PROMPT_CHIPS.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  onClick={() => onSendMessage(chip.prompt)}
                  className="rounded-full border border-stand-border bg-stand-surface px-3 py-1.5 text-xs font-medium text-stand-ivory transition hover:border-stand-amber hover:text-stand-amber"
                >
                  {chip.label}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[94%] rounded-xl px-3 py-2 text-xs leading-relaxed ${
                  msg.role === "user"
                    ? "bg-stand-amber font-medium text-stand-bg"
                    : "border border-stand-border/80 bg-stand-surface text-stand-ivory"
                }`}
              >
                {msg.role === "assistant" ? (
                  <>
                    <div className="markdown-tutor">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {msg.content || (streaming ? "..." : "")}
                      </ReactMarkdown>
                    </div>
                    {msg.sheetCards &&
                      msg.sheetCards.map((card) => (
                        <SheetCard
                          key={card.sheet_id}
                          sheet={card}
                          latestState={generatedSheets.find(
                            (g) => g.sheet_id === card.sheet_id
                          )}
                          onOpen={() => onOpenGeneratedSheet(card)}
                          onSave={() => onSaveGeneratedSheet(card.sheet_id)}
                        />
                      ))}
                  </>
                ) : (
                  <div>
                    {msg.selections && msg.selections.length > 0 && (
                      <div className="mb-1.5 flex flex-wrap gap-1">
                        {msg.selections.map((sel, sIdx) => (
                          <button
                            key={sel.id ?? `msg-sel-${sIdx}`}
                            type="button"
                            onClick={() => onJumpToSelection?.(sel)}
                            title="Jump to bars in score"
                            className="inline-flex max-w-full items-center gap-1 rounded-full bg-black/20 px-2 py-0.5 text-[10px] font-semibold text-stand-bg transition hover:bg-black/30"
                          >
                            <Music className="h-2.5 w-2.5 shrink-0" />
                            <span className="truncate">
                              {sel.label ||
                                (sel.bar_start !== null
                                  ? `${sel.piece_title || "Score"} · Bars ${sel.bar_start}${
                                      sel.bar_end && sel.bar_end !== sel.bar_start
                                        ? `–${sel.bar_end}`
                                        : ""
                                    }`
                                  : `${sel.piece_title || "Score"} · p.${sel.page}`)}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="whitespace-pre-wrap">{msg.content}</div>
                  </div>
                )}
              </div>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      <ChatInput
        disabled={false}
        streaming={streaming}
        voiceCapabilities={voiceCapabilities}
        pendingSelections={pendingSelections}
        onRemoveSelection={onRemoveSelection}
        inputRef={chatInputRef}
        onSend={onSendMessage}
        onStop={onStopStreaming}
      />
    </div>
  );
}
