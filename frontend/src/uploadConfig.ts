/**
 * Mirrors backend Document Intelligence limits
 * (app.document_intelligence.validation + settings).
 * Keep in sync with backend/app/core/config.py UPLOAD_* values.
 */

export const ALLOWED_EXTENSIONS = [
  ".pdf",
  ".docx",
  ".xlsx",
  ".csv",
  ".pptx",
  ".json",
  ".jpg",
  ".jpeg",
  ".png",
  ".webp",
  ".tiff",
  ".tif",
] as const;

export const IMAGE_EXTENSIONS = [
  ".jpg",
  ".jpeg",
  ".png",
  ".webp",
] as const;

/** Primary formats highlighted in the UI (backend also allows pptx/json/tiff). */
export const PRIMARY_FORMATS_LABEL = "PDF, DOCX, XLSX, CSV, JPG, PNG, WEBP";

/** Chat paperclip picker — documents + supported images (no SVG/GIF). */
export const PICKER_ACCEPT =
  ".pdf,.docx,.xlsx,.csv,.jpg,.jpeg,.png,.webp";

export const ACCEPT_ATTR = ALLOWED_EXTENSIONS.join(",");

export const UPLOAD_MAX_FILE_BYTES = 25 * 1024 * 1024;
export const UPLOAD_MAX_FILES_PER_BATCH = 10;
export const UPLOAD_MAX_BATCH_BYTES = 100 * 1024 * 1024;

export type LocalFilePhase =
  | "selected"
  | "uploading"
  | "uploaded"
  | "processing"
  | "ready"
  | "failed"
  | "rejected";

/** Statuses that allow chat send (DI ready or conversion-only stored). */
export function isSendReadyPhase(phase: LocalFilePhase): boolean {
  return phase === "ready";
}

export type AttachmentItem = {
  localId: string;
  file?: File;
  name: string;
  size: number;
  extension: string;
  phase: LocalFilePhase;
  progress: number;
  documentId?: number;
  status?: string;
  error?: string | null;
  /** Blob URL for local image thumbnail only — never a private storage URL. */
  previewUrl?: string;
};

export function isImageExtension(ext: string): boolean {
  return (IMAGE_EXTENSIONS as readonly string[]).includes(ext.toLowerCase());
}

/** Shrink a blob:/object URL to a small JPEG data URL for localStorage history. */
export function shrinkPreviewToDataUrl(
  previewUrl: string,
  maxEdge = 72,
  quality = 0.72,
): Promise<string | undefined> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      try {
        const scale = Math.min(1, maxEdge / Math.max(img.width, img.height));
        const w = Math.max(1, Math.round(img.width * scale));
        const h = Math.max(1, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(undefined);
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/jpeg", quality));
      } catch {
        resolve(undefined);
      }
    };
    img.onerror = () => resolve(undefined);
    img.src = previewUrl;
  });
}

/** Snapshot ready composer attachments into message history (no re-upload). */
export async function snapshotReadyAttachments(
  items: AttachmentItem[],
  options?: { includeFailedPdfsForConversion?: boolean },
): Promise<
  Array<{
    documentId: number;
    name: string;
    size: number;
    extension: string;
    previewDataUrl?: string;
  }>
> {
  const includeFailedPdfsForConversion = Boolean(
    options?.includeFailedPdfsForConversion,
  );
  const ready = items.filter((a) => {
    if (typeof a.documentId !== "number") return false;
    // DI ready / conversion stored
    if (a.phase === "ready" || a.status === "stored") return true;
    // PDF still usable for local conversion even if DI embed failed
    if (
      includeFailedPdfsForConversion &&
      a.phase === "failed" &&
      a.extension === ".pdf"
    ) {
      return true;
    }
    return false;
  });
  const out: Array<{
    documentId: number;
    name: string;
    size: number;
    extension: string;
    previewDataUrl?: string;
  }> = [];
  for (const item of ready) {
    let previewDataUrl: string | undefined;
    if (isImageExtension(item.extension) && item.previewUrl) {
      previewDataUrl = await shrinkPreviewToDataUrl(item.previewUrl);
    }
    out.push({
      documentId: item.documentId as number,
      name: item.name,
      size: item.size,
      extension: item.extension,
      previewDataUrl,
    });
  }
  return out;
}

export function extensionOf(filename: string): string {
  const i = filename.lastIndexOf(".");
  return i >= 0 ? filename.slice(i).toLowerCase() : "";
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function validateLocalFiles(files: File[]): {
  accepted: File[];
  rejected: Array<{ name: string; reason: string }>;
} {
  const accepted: File[] = [];
  const rejected: Array<{ name: string; reason: string }> = [];

  if (files.length > UPLOAD_MAX_FILES_PER_BATCH) {
    return {
      accepted: [],
      rejected: files.map((f) => ({
        name: f.name,
        reason: `Batch limit is ${UPLOAD_MAX_FILES_PER_BATCH} files.`,
      })),
    };
  }

  let batch = 0;
  for (const file of files) {
    const ext = extensionOf(file.name);
    if (!ALLOWED_EXTENSIONS.includes(ext as (typeof ALLOWED_EXTENSIONS)[number])) {
      rejected.push({
        name: file.name,
        reason: `Unsupported type (${ext || "unknown"}). Allowed: ${PRIMARY_FORMATS_LABEL}.`,
      });
      continue;
    }
    if (file.size > UPLOAD_MAX_FILE_BYTES) {
      rejected.push({
        name: file.name,
        reason: `Exceeds ${formatBytes(UPLOAD_MAX_FILE_BYTES)} limit.`,
      });
      continue;
    }
    if (batch + file.size > UPLOAD_MAX_BATCH_BYTES) {
      rejected.push({
        name: file.name,
        reason: `Would exceed batch limit of ${formatBytes(UPLOAD_MAX_BATCH_BYTES)}.`,
      });
      continue;
    }
    batch += file.size;
    accepted.push(file);
  }

  return { accepted, rejected };
}

export function mapBackendStatusToPhase(status: string): LocalFilePhase {
  const s = (status || "").toLowerCase();
  // conversion-only after clean scan — usable for convert requests without DI embed
  if (s === "ready" || s === "stored") return "ready";
  if (s === "failed" || s === "expired") return "failed";
  if (s === "uploaded") return "uploaded";
  if (s === "validating" || s === "processing") return "processing";
  return "processing";
}
