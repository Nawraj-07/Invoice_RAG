import type { ChangeEvent } from "react";

import { ENABLE_KB_SIDEBAR } from "../featureFlags";
import type { Conversation } from "../types";
import type { AttachmentItem } from "../uploadConfig";

type Props = {
  conversations: Conversation[];
  activeId: string | null;
  attachments: AttachmentItem[];
  attachError: string | null;
  uploading: boolean;
  loading: boolean;
  collapsed?: boolean;
  onNewChat: () => void;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onUploadFiles: (files: File[]) => void;
};

function formatDate(ts: number): string {
  try {
    return new Date(ts).toLocaleDateString(undefined, {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  } catch {
    return "";
  }
}

/** Chat history + KB upload — lives under primary nav (below PDF-Xcel). */
export function ChatRailPanels({
  conversations,
  activeId,
  attachments,
  attachError,
  uploading,
  loading,
  collapsed = false,
  onNewChat,
  onSelectConversation,
  onDeleteConversation,
  onUploadFiles,
}: Props) {
  if (collapsed) return null;

  const readyCount = attachments.filter(
    (a) =>
      a.phase === "ready" ||
      a.status === "stored" ||
      a.status === "ready",
  ).length;

  function onFileInputChange(event: ChangeEvent<HTMLInputElement>) {
    const files = event.target.files;
    if (files?.length) onUploadFiles(Array.from(files));
    event.target.value = "";
  }

  return (
    <div
      className="sidebar-chat-rail"
      aria-label={
        ENABLE_KB_SIDEBAR
          ? "Chat history and knowledge base"
          : "Chat history"
      }
    >
      <section className="chat-rail-section">
        <div className="chat-rail-heading">
          <span>Chat History</span>
          <button
            type="button"
            className="chat-rail-add"
            onClick={onNewChat}
            disabled={loading}
            title="New conversation"
            aria-label="New conversation"
          >
            +
          </button>
        </div>
        {conversations.length === 0 ? (
          <p className="chat-rail-empty">No conversations yet</p>
        ) : (
          <ul className="chat-rail-history">
            {conversations.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={[
                    "chat-rail-item",
                    item.id === activeId ? "chat-rail-item--active" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  onClick={() => onSelectConversation(item.id)}
                  title={item.title}
                >
                  <span className="chat-rail-item-title">{item.title}</span>
                  <span className="chat-rail-item-date">
                    {formatDate(item.updatedAt)}
                  </span>
                </button>
                <button
                  type="button"
                  className="chat-rail-delete"
                  title="Delete conversation"
                  aria-label={`Delete ${item.title}`}
                  onClick={() => onDeleteConversation(item.id)}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {ENABLE_KB_SIDEBAR ? (
        <section className="chat-rail-section chat-rail-kb">
          <div className="chat-rail-heading">
            <span>Knowledge Base (PDF/TXT)</span>
          </div>
          <label
            className={[
              "kb-upload-btn",
              uploading ? "kb-upload-btn--busy" : "",
            ]
              .filter(Boolean)
              .join(" ")}
          >
            <input
              type="file"
              accept=".pdf,.txt,application/pdf,text/plain"
              multiple
              disabled={uploading || loading}
              onChange={onFileInputChange}
              hidden
            />
            Upload PDF/TXT
          </label>
          {attachError ? (
            <p className="chat-rail-error" role="alert">
              {attachError}
            </p>
          ) : null}
          <p className="chat-rail-kb-status">
            {readyCount > 0
              ? `${readyCount} file${readyCount === 1 ? "" : "s"} ready for this chat.`
              : attachments.length > 0
                ? "Processing uploads…"
                : "No PDFs indexed yet."}
          </p>
          {attachments.length > 0 ? (
            <ul className="kb-file-list">
              {attachments.map((a) => (
                <li key={a.localId} title={a.name}>
                  <span className="kb-file-name">{a.name}</span>
                  <span className="kb-file-phase">{a.phase}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
