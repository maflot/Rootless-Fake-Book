import { useEffect, useRef, useState } from "react";
import { ImagePlus, Loader2, Upload, X } from "lucide-react";
import { importLeadSheetImage, type ImportStatusEvent } from "../api/client";
import type { GeneratedSheetInfo } from "../types/rfb";

interface ImportModalProps {
  open: boolean;
  initialFile?: File | null;
  onClose: () => void;
  onImported: (sheet: GeneratedSheetInfo) => void;
}

const CHAPTER_OPTIONS = [
  { id: "standards", label: "Standards" },
  { id: "weihnachten", label: "Weihnachten" },
  { id: "kinderlieder", label: "Kinderlieder" },
  { id: "anderes", label: "Anderes" },
  { id: "practice", label: "Practice" },
];

const ACCEPTED_TYPES = new Set(["image/png", "image/jpeg", "image/jpg", "image/webp"]);

function isValidImageFile(file: File): boolean {
  if (ACCEPTED_TYPES.has(file.type.toLowerCase())) return true;
  return /\.(png|jpe?g|webp)$/i.test(file.name);
}

export function ImportModal({
  open,
  initialFile = null,
  onClose,
  onImported,
}: ImportModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [chapter, setChapter] = useState("standards");
  const [instructions, setInstructions] = useState("");
  const [converting, setConverting] = useState(false);
  const [statusInfo, setStatusInfo] = useState<ImportStatusEvent | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (open && initialFile) {
      setFile(initialFile);
      setErrorMsg(null);
      setStatusInfo(null);
    }
  }, [open, initialFile]);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  // Support Cmd+V / Ctrl+V image paste while modal is open
  useEffect(() => {
    if (!open || converting) return;
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of Array.from(items)) {
        if (item.type.startsWith("image/")) {
          const pasted = item.getAsFile();
          if (pasted && isValidImageFile(pasted)) {
            e.preventDefault();
            setFile(pasted);
            setErrorMsg(null);
            break;
          }
        }
      }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [open, converting]);

  if (!open) return null;

  const pickFile = (candidate: File | null) => {
    if (!candidate) return;
    if (!isValidImageFile(candidate)) {
      setErrorMsg("Unsupported file type. Select a PNG, JPEG, or WebP image.");
      return;
    }
    setFile(candidate);
    setErrorMsg(null);
  };

  const handleClose = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setConverting(false);
    setStatusInfo(null);
    setErrorMsg(null);
    onClose();
  };

  const handleConvert = async () => {
    if (!file || converting) return;
    setConverting(true);
    setErrorMsg(null);
    setStatusInfo({ stage: "transcribing", message: "Uploading lead sheet..." });

    const controller = new AbortController();
    abortRef.current = controller;

    const form = new FormData();
    form.append("file", file);
    form.append("chapter", chapter);
    if (instructions.trim()) {
      form.append("instructions", instructions.trim());
    }

    let importedSheet: GeneratedSheetInfo | null = null;
    let streamError: string | null = null;

    try {
      await importLeadSheetImage(
        form,
        {
          onStatus: (st) => setStatusInfo(st),
          onReady: (sheet) => {
            importedSheet = sheet;
          },
          onError: (msg) => {
            streamError = msg;
          },
        },
        controller.signal
      );

      if (streamError) {
        setErrorMsg(streamError);
      } else if (importedSheet) {
        setStatusInfo(null);
        setFile(null);
        setInstructions("");
        onImported(importedSheet);
        onClose();
      }
    } catch (err) {
      if ((err as { name?: string })?.name !== "AbortError") {
        setErrorMsg(err instanceof Error ? err.message : "Image conversion failed");
      }
    } finally {
      setConverting(false);
      abortRef.current = null;
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md overflow-hidden rounded-2xl border border-stand-border bg-stand-surface shadow-2xl">
        <div className="flex items-center justify-between border-b border-stand-border px-4 py-3">
          <div className="flex items-center gap-2">
            <ImagePlus className="h-4 w-4 text-stand-amber" />
            <h2 className="text-sm font-semibold text-stand-ivory">Import Lead Sheet Image</h2>
          </div>
          <button
            type="button"
            onClick={handleClose}
            className="flex h-7 w-7 items-center justify-center rounded-md text-stand-muted hover:bg-stand-elevated hover:text-stand-ivory"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 p-4">
          {errorMsg && (
            <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
              {errorMsg}
            </div>
          )}

          {/* Dropzone / File picker + Preview */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              pickFile(e.dataTransfer.files?.[0] ?? null);
            }}
            onClick={() => !converting && fileInputRef.current?.click()}
            className={`cursor-pointer rounded-xl border border-dashed p-3 text-center transition ${
              dragActive
                ? "border-stand-amber bg-stand-amber/10"
                : "border-stand-border bg-stand-bg/60 hover:border-stand-amber/60"
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
              className="hidden"
            />
            {previewUrl && file ? (
              <div className="flex items-center gap-3 text-left">
                <img
                  src={previewUrl}
                  alt="Preview"
                  className="h-20 w-16 shrink-0 rounded border border-stand-border bg-white object-contain"
                />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs font-medium text-stand-ivory">
                    {file.name}
                  </div>
                  <div className="mt-0.5 text-[11px] text-stand-muted">
                    {Math.max(1, Math.round(file.size / 1024))} KB · Click or paste (⌘V) to replace
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center py-4 text-xs text-stand-muted">
                <Upload className="mb-1.5 h-5 w-5 text-stand-amber/80" />
                <span className="font-medium text-stand-ivory">
                  Drop PNG/JPG/WebP, click to choose, or press ⌘V
                </span>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <select
              value={chapter}
              onChange={(e) => setChapter(e.target.value)}
              disabled={converting}
              aria-label="Target chapter"
              className="rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory focus:border-stand-amber focus:outline-none disabled:opacity-60"
            >
              {CHAPTER_OPTIONS.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>

            <input
              type="text"
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              disabled={converting}
              placeholder="Optional note, e.g. melody & chords only"
              className="sm:col-span-2 rounded-lg border border-stand-border bg-stand-bg px-2.5 py-1.5 text-xs text-stand-ivory placeholder:text-stand-muted/60 focus:border-stand-amber focus:outline-none disabled:opacity-60"
            />
          </div>

          {converting && statusInfo && (
            <div className="flex items-center gap-2 rounded-lg border border-stand-amber/30 bg-stand-amber/10 px-3 py-2 text-xs text-stand-amber">
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
              <span className="truncate">
                {statusInfo.message || `${statusInfo.stage}...`}
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-stand-border bg-stand-bg/40 px-4 py-2.5">
          <button
            type="button"
            onClick={handleClose}
            className="rounded-lg px-3 py-1.5 text-xs font-medium text-stand-muted hover:text-stand-ivory"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => void handleConvert()}
            disabled={!file || converting}
            className="inline-flex items-center gap-1.5 rounded-lg bg-stand-amber px-4 py-1.5 text-xs font-semibold text-stand-bg transition hover:bg-stand-amber/90 disabled:opacity-40"
          >
            {converting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Converting...</span>
              </>
            ) : (
              <span>Convert</span>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
