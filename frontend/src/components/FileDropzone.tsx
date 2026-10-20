import { UploadCloud } from "lucide-react";
import { useRef, useState } from "react";
import type { DragEvent } from "react";

const MAX_BYTES = 50 * 1024 * 1024;
const ALLOWED = [".csv", ".xlsx", ".xls"];

/** Client-side pre-check only; the server stays authoritative. */
export function validateFile(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ALLOWED.some((ext) => name.endsWith(ext))) return "Only CSV and Excel files are supported";
  if (file.size > MAX_BYTES) return "File exceeds 50 MB";
  return null;
}

interface FileDropzoneProps {
  onFile: (file: File) => void;
  disabled?: boolean;
}

export function FileDropzone({ onFile, disabled = false }: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handle = (file: File | undefined) => {
    if (!file) return;
    const problem = validateFile(file);
    setError(problem);
    if (!problem) onFile(file);
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (!disabled) handle(e.dataTransfer.files?.[0]);
  };

  return (
    <div className="space-y-2">
      <div
        data-testid="dropzone"
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(e) => {
          if (!disabled && (e.key === "Enter" || e.key === " ")) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300 ${
          dragging ? "border-primary bg-primary-50" : "border-frost-dark bg-frost-light/40 hover:bg-frost-light"
        } ${disabled ? "cursor-not-allowed opacity-60" : ""}`}
      >
        <UploadCloud className="h-8 w-8 text-primary-400" aria-hidden="true" />
        <p className="text-sm font-medium text-primary-900">Drag a file here, or click to browse</p>
        <p className="text-xs text-muted-700">CSV or Excel (.xlsx, .xls), up to 50 MB</p>
        <input
          ref={inputRef}
          type="file"
          accept=".csv,.xlsx,.xls"
          className="hidden"
          aria-label="Choose dataset file"
          disabled={disabled}
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            handle(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
