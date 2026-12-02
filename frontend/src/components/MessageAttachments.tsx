import type { MessageAttachment } from "../types";
import { downloadDocument } from "../conversionApi";
import {
  formatBytes,
  isImageExtension,
} from "../uploadConfig";

type Props = {
  items: MessageAttachment[];
};

function fileGlyph(ext: string): string {
  const e = (ext || "").toLowerCase();
  if (e === ".pdf") return "PDF";
  if (e === ".docx") return "DOC";
  if (e === ".xlsx") return "XLS";
  if (e === ".csv") return "CSV";
  if (isImageExtension(e)) return "IMG";
  const bare = e.replace(".", "").toUpperCase();
  return bare.slice(0, 4) || "FILE";
}

export function MessageAttachments({ items }: Props) {
  if (!items.length) return null;

  return (
    <ul className="msg-attach-list" aria-label="Attached documents">
      {items.map((item) => {
        const showThumb =
          Boolean(item.previewDataUrl) && isImageExtension(item.extension);
        return (
          <li
            key={`${item.documentId}-${item.name}`}
            className="msg-attach-chip"
            title={item.name}
          >
            {showThumb ? (
              <img
                className="msg-attach-thumb"
                src={item.previewDataUrl}
                alt=""
                width={28}
                height={28}
              />
            ) : (
              <span className="msg-attach-icon" aria-hidden>
                {fileGlyph(item.extension)}
              </span>
            )}
            <span className="msg-attach-body">
              <span className="msg-attach-name">{item.name}</span>
              <span className="msg-attach-meta">{formatBytes(item.size)}</span>
            </span>
            {item.downloadable ? (
              <button
                type="button"
                className="ghost-btn msg-attach-download"
                onClick={() => void downloadDocument(item.documentId, item.name)}
              >
                Download
              </button>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
