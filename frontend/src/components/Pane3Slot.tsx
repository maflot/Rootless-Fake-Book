import { Trash2, X } from "lucide-react";
import type {
  ChatMessage,
  ContextMode,
  GeneratedSheetInfo,
  PieceFullDetail,
  PieceSummary,
  RegionsDocument,
  RenderResult,
  ScoreSelection,
  VoiceCapabilities,
} from "../types/rfb";
import { ScorePane } from "./ScorePane";
import { TutorChat } from "./TutorChat";

export type Pane3Mode = "piece" | "reference" | "tutor";

interface Pane3SlotProps {
  mode: Pane3Mode;
  onChangeMode: (mode: Pane3Mode) => void;
  onClosePane: () => void;

  // Mode 1: Current Piece View
  activePiece: PieceFullDetail | null;
  activeRender: RenderResult | null;
  activeRenderLoading: boolean;
  activeRenderError: string | null;
  pieceViewIndex: number;
  pieceSubPageIndex: number;
  onChangePieceView: (viewIdx: number, subPageIdx?: number) => void;
  onRetryActiveRender: () => void;

  // Mode 2: Pinned Reference Sheet
  allPieces: PieceSummary[];
  refPieceId: string | null;
  refPiece: PieceFullDetail | null;
  refRender: RenderResult | null;
  refRenderLoading: boolean;
  refRenderError: string | null;
  refViewIndex: number;
  refSubPageIndex: number;
  onSelectRefPiece: (pieceId: string) => void;
  onChangeRefView: (viewIdx: number, subPageIdx?: number) => void;
  onRetryRefRender: () => void;

  // Generated sheets shared with score panes
  generatedSheets: GeneratedSheetInfo[];
  pane3GeneratedId: string | null;
  onSelectPane3Generated: (sheetId: string | null) => void;
  onOpenGeneratedInPane2: (sheet: GeneratedSheetInfo) => void;
  onSaveGeneratedSheet: (sheetId: string) => Promise<void>;

  // Selection overlay & chat chips
  activeRegions?: RegionsDocument | null;
  refRegions?: RegionsDocument | null;
  generatedRegionsMap?: Record<string, RegionsDocument>;
  selectionActive?: boolean;
  flashedSelection?: ScoreSelection | null;
  pendingSelections?: ScoreSelection[];
  chatInputRef?: React.RefObject<HTMLTextAreaElement>;
  onAttachSelection?: (sel: ScoreSelection) => void;
  onElaborateSelection?: (sel: ScoreSelection) => void;
  onRemoveSelection?: (selId: string) => void;
  onJumpToSelection?: (sel: ScoreSelection) => void;

  // Mode 3: Docked AI Tutor
  messages: ChatMessage[];
  streaming: boolean;
  contextMode: ContextMode;
  voiceCapabilities: VoiceCapabilities | null;
  onChangeContextMode: (mode: ContextMode) => void;
  onSendMessage: (text: string) => void;
  onStopStreaming: () => void;
  onClearMessages: () => void;
}

const CONTEXT_OPTIONS: Array<{ id: ContextMode; label: string }> = [
  { id: "off", label: "Off" },
  { id: "chords", label: "Chords" },
  { id: "full", label: "Full" },
];

export function Pane3Slot({
  mode,
  onChangeMode,
  onClosePane,
  activePiece,
  activeRender,
  activeRenderLoading,
  activeRenderError,
  pieceViewIndex,
  pieceSubPageIndex,
  onChangePieceView,
  onRetryActiveRender,
  allPieces,
  refPieceId,
  refPiece,
  refRender,
  refRenderLoading,
  refRenderError,
  refViewIndex,
  refSubPageIndex,
  onSelectRefPiece,
  onChangeRefView,
  onRetryRefRender,
  generatedSheets,
  pane3GeneratedId,
  onSelectPane3Generated,
  onOpenGeneratedInPane2,
  onSaveGeneratedSheet,
  activeRegions = null,
  refRegions = null,
  generatedRegionsMap = {},
  selectionActive = false,
  flashedSelection = null,
  pendingSelections = [],
  chatInputRef,
  onAttachSelection,
  onElaborateSelection,
  onRemoveSelection,
  onJumpToSelection,
  messages,
  streaming,
  contextMode,
  voiceCapabilities,
  onChangeContextMode,
  onSendMessage,
  onStopStreaming,
  onClearMessages,
}: Pane3SlotProps) {
  return (
    <div className="flex h-full w-full flex-col overflow-hidden border-l border-stand-border bg-stand-bg">
      {/* One slim 36px bar */}
      <div className="flex h-9 shrink-0 items-center justify-between gap-1.5 border-b border-stand-border bg-stand-surface/90 px-2">
        <div className="flex items-center gap-0.5 rounded-md bg-stand-bg p-0.5">
          {(
            [
              ["piece", "View"],
              ["reference", "Ref"],
              ["tutor", "Tutor"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => onChangeMode(id)}
              className={`rounded px-2 py-0.5 text-[11px] font-medium transition ${
                mode === id
                  ? "bg-stand-amber text-stand-bg"
                  : "text-stand-muted hover:text-stand-ivory"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex min-w-0 items-center gap-1">
          {mode === "tutor" && (
            <>
              <div className="flex items-center rounded-md border border-stand-border/80 bg-stand-bg p-0.5">
                {CONTEXT_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => onChangeContextMode(opt.id)}
                    title={`Context: ${opt.label}`}
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium transition ${
                      contextMode === opt.id
                        ? "bg-stand-amber/25 text-stand-amber"
                        : "text-stand-muted hover:text-stand-ivory"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              {messages.length > 0 && (
                <button
                  type="button"
                  onClick={onClearMessages}
                  title="Clear chat"
                  className="flex h-7 w-7 items-center justify-center rounded text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </>
          )}

          {mode === "reference" && (
            <select
              value={refPieceId ?? ""}
              onChange={(e) => onSelectRefPiece(e.target.value)}
              aria-label="Pinned reference sheet"
              className="min-w-0 max-w-[150px] truncate rounded border border-stand-border bg-stand-bg px-1.5 py-0.5 text-[11px] text-stand-ivory focus:border-stand-amber focus:outline-none"
            >
              {allPieces.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={onClosePane}
            title="Close 3rd pane"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1">
        {mode === "piece" && (
          <ScorePane
            piece={activePiece}
            renderData={activeRender}
            renderLoading={activeRenderLoading}
            renderError={activeRenderError}
            viewIndex={pieceViewIndex}
            subPageIndex={pieceSubPageIndex}
            generatedSheets={generatedSheets}
            activeGeneratedId={pane3GeneratedId}
            onSelectGenerated={onSelectPane3Generated}
            onSaveGenerated={onSaveGeneratedSheet}
            onChangeView={onChangePieceView}
            onRetryRender={onRetryActiveRender}
            regions={pane3GeneratedId ? generatedRegionsMap[pane3GeneratedId] ?? null : activeRegions}
            selectionActive={selectionActive}
            flashedSelection={flashedSelection}
            onAttachSelection={onAttachSelection}
            onElaborateSelection={onElaborateSelection}
          />
        )}

        {mode === "reference" && (
          <ScorePane
            piece={refPiece}
            renderData={refRender}
            renderLoading={refRenderLoading}
            renderError={refRenderError}
            viewIndex={refViewIndex}
            subPageIndex={refSubPageIndex}
            onChangeView={onChangeRefView}
            onRetryRender={onRetryRefRender}
            regions={refRegions}
            selectionActive={selectionActive}
            flashedSelection={flashedSelection}
            onAttachSelection={onAttachSelection}
            onElaborateSelection={onElaborateSelection}
          />
        )}

        {mode === "tutor" && (
          <TutorChat
            messages={messages}
            streaming={streaming}
            voiceCapabilities={voiceCapabilities}
            generatedSheets={generatedSheets}
            pendingSelections={pendingSelections}
            chatInputRef={chatInputRef}
            onRemoveSelection={onRemoveSelection}
            onJumpToSelection={onJumpToSelection}
            onSendMessage={onSendMessage}
            onStopStreaming={onStopStreaming}
            onOpenGeneratedSheet={onOpenGeneratedInPane2}
            onSaveGeneratedSheet={onSaveGeneratedSheet}
          />
        )}
      </div>
    </div>
  );
}
