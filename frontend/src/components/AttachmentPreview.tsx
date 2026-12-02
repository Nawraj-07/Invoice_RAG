import { DocumentStatusBadge } from "./DocumentStatusBadge";
import {
  AttachmentItem,
  extensionOf,
  formatBytes,
  isImageExtension,
} from "../uploadConfig";

type Props = {
  items: AttachmentItem[];
  onRemoveFromChat: (localId: string) => void;
  onDeleteUploaded?: (localId: string) => void;
  /** Compact chips inside the composer (default). */
  variant?: "inline" | "panel";
  /** When true, PDFs with a server id are treated as ready for local Excel conversion. */
  conversionIntent?: boolean;
};

function typeLabel(name: string): string {
  const ext = extensionOf(name).replace(".", "").toUpperCase() || "FILE";
  return ext;
}

function fileGlyph(ext: string): string {
  const e = ext.toLowerCase();
  if (e === ".pdf") return "PDF";
  if (e === ".docx") return "DOC";
  if (e === ".xlsx") return "XLS";
  if (e === ".csv") return "CSV";
  if (isImageExtension(e)) return "IMG";
  return typeLabel(ext.startsWith(".") ? `file${ext}` : ext);
}

export function AttachmentPreview({
  items,
  onRemoveFromChat,
  onDeleteUploaded,
  variant = "inline",
  conversionIntent = false,
}: Props) {
  if (!items.length) return null;

  const listClass =
    variant === "inline" ? "attach-chip-list" : "attach-preview-list";

  return (
    <div
      className={
        variant === "inline" ? "attach-chips" : "attach-preview"
      }
      aria-label="Attachments"
    >
      {variant === "panel" ? (
        <div className="attach-preview-title">Attachments</div>
      ) : null}
      <ul className={listClass}>
        {items.map((item) => {
          const uploaded = Boolean(item.documentId);
          const showThumb =
            Boolean(item.previewUrl) && isImageExtension(item.extension);
          // PDF→Excel is local: a stored/failed-DI PDF with a document id is usable.
          const convertiblePdf =
            conversionIntent &&
            uploaded &&
            item.extension === ".pdf" &&
            item.phase !== "uploading" &&
            item.phase !== "selected";
          const statusKey = convertiblePdf
            ? "ready"
            : item.phase === "uploading"
              ? "uploading"
              : item.status === "stored"
                ? "ready"
                : item.status || item.phase;
          const showError = Boolean(item.error) && !convertiblePdf;
          const chipClass = [
            "attach-chip",
            !convertiblePdf &&
            (item.phase === "failed" || item.phase === "rejected")
              ? "attach-chip--error"
              : "",
            convertiblePdf ||
            item.phase === "ready" ||
            item.status === "stored"
              ? "attach-chip--ready"
              : "",
            item.phase === "uploading" || item.phase === "processing"
              ? "attach-chip--busy"
              : "",
          ]
            .filter(Boolean)
            .join(" ");

          return (
            <li key={item.localId} className={chipClass} title={item.name}>
              {showThumb ? (
                <img
                  className="attach-chip-thumb"
                  src={item.previewUrl}
                  alt=""
                  width={28}
                  height={28}
                />
              ) : (
                <span className="attach-chip-icon" aria-hidden>
                  {fileGlyph(item.extension)}
                </span>
              )}
              <span className="attach-chip-body">
                <span className="attach-chip-name">{item.name}</span>
                <span className="attach-chip-meta">
                  <span>{formatBytes(item.size)}</span>
                  <DocumentStatusBadge status={statusKey} compact />
                </span>
                {item.phase === "uploading" ? (
                  <span
                    className="attach-chip-progress"
                    role="progressbar"
                    aria-valuenow={item.progress}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  >
                    <span
                      className="attach-chip-progress-bar"
                      style={{ width: `${item.progress}%` }}
                    />
                  </span>
                ) : null}
                {showError ? (
                  <span className="attach-chip-error">{item.error}</span>
                ) : null}
                {convertiblePdf && item.phase === "failed" ? (
                  <span className="attach-chip-note">
                    Ready to convert locally (no embeddings)
                  </span>
                ) : null}
              </span>
              {uploaded && onDeleteUploaded ? (
                <button
                  type="button"
                  className="attach-chip-menu"
                  title="Permanently delete from server"
                  aria-label={`Delete ${item.name} from server`}
                  onClick={() => onDeleteUploaded(item.localId)}
                >
                  ⋮
                </button>
              ) : null}
              <button
                type="button"
                className="attach-chip-remove"
                title={
                  uploaded
                    ? "Remove from this message (keeps uploaded file)"
                    : "Remove"
                }
                aria-label={`Remove ${item.name} from message`}
                onClick={() => onRemoveFromChat(item.localId)}
              >
                ×
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
