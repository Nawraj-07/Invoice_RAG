import type { ChangeEvent, ReactNode } from "react";

import type { Conversation } from "../types";
import type { AttachmentItem } from "../uploadConfig";

type Props = {
  conversations: Conversation[];
  activeId: string | null;
  attachments: AttachmentItem[];
  attachError: string | null;
  uploading: boolean;
  loading: boolean;
  onNewChat: () => void;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  onUploadFiles: (files: File[]) => void;
  children: ReactNode;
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

export function ChatWorkspace({
  conversations,
  activeId,
  attachments,
  attachError,
  uploading,
  loading,
  onNewChat,
  onSelectConversation,
  onDeleteConversation,
  onUploadFiles,
  children,
}: Props) {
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
    <div className="chat-workspace">
      <header className="chat-workspace-pagehead">
        <h1>Chatbot</h1>
        <p>AI assistant for CA practice — grounded in your uploaded PDFs.</p>
      </header>

      <div className="chat-workspace-body">
        <aside className="chat-rail" aria-label="Chat history and knowledge base">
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
        </aside>

        <section className="chat-pane">{children}</section>
      </div>
    </div>
  );
}
