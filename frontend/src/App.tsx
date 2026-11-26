import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { postChat } from "./chatApi";
import { ConversationView } from "./components/ConversationView";
import { FileDropzone } from "./components/FileDropzone";
import { MessageComposer } from "./components/MessageComposer";
import { Sidebar } from "./components/Sidebar";
import { WelcomeScreen } from "./components/WelcomeScreen";
import {
  deleteDocument,
  ensureServerConversation,
  getDocumentStatus,
  uploadDocuments,
} from "./documentsApi";
import {
  createEmptyConversation,
  deleteConversation,
  loadConversations,
  saveConversation,
  titleFromQuestion,
} from "./sessionHistory";
import type { ChatMessage, Conversation, HistoryTurn } from "./types";
import {
  AttachmentItem,
  isImageExtension,
  extensionOf,
  mapBackendStatusToPhase,
  snapshotReadyAttachments,
  validateLocalFiles,
} from "./uploadConfig";

function makeId(prefix: string) {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
}

function isBusyPhase(phase: AttachmentItem["phase"]): boolean {
  return (
    phase === "selected" ||
    phase === "uploading" ||
    phase === "uploaded" ||
    phase === "processing"
  );
}

export default function App() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [pendingRetry, setPendingRetry] = useState<string | null>(null);
  const [attachments, setAttachments] = useState<AttachmentItem[]>([]);
  const [attachError, setAttachError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const uploadingRef = useRef(false);

  useEffect(() => {
    const stored = loadConversations();
    setConversations(stored);
    if (stored[0]) setActiveId(stored[0].id);
  }, []);

  const active = useMemo(
    () => conversations.find((item) => item.id === activeId) ?? null,
    [conversations, activeId],
  );

  const hasMessages = (active?.messages.length ?? 0) > 0;

  const readyDocIds = useMemo(
    () =>
      attachments
        .filter((a) => a.phase === "ready" && a.documentId != null)
        .map((a) => a.documentId as number),
    [attachments],
  );

  const hasBusyAttachments = useMemo(
    () => attachments.some((a) => isBusyPhase(a.phase)),
    [attachments],
  );

  const persist = useCallback((conversation: Conversation) => {
    saveConversation(conversation);
    setConversations((prev) => {
      const others = prev.filter((item) => item.id !== conversation.id);
      return [conversation, ...others].sort((a, b) => b.updatedAt - a.updatedAt);
    });
  }, []);

  function startNewChat() {
    const next = createEmptyConversation();
    persist(next);
    setActiveId(next.id);
    setDraft("");
    setPendingRetry(null);
    setAttachments([]);
    setAttachError(null);
    setMobileOpen(false);
  }

  function ensureActiveConversation(): Conversation {
    if (active) return active;
    const next = createEmptyConversation();
    persist(next);
    setActiveId(next.id);
    return next;
  }

  const syncServerConversation = useCallback(async () => {
    const conversation = ensureActiveConversation();
    if (conversation.serverId) return conversation.serverId;
    const serverId = await ensureServerConversation(
      conversation.title || "New chat",
    );
    if (!serverId) return null;
    const next = { ...conversation, serverId };
    persist(next);
    return serverId;
  }, [active, persist]);

  const pollAttachmentStatus = useCallback(
    async (localId: string, documentId: number) => {
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        try {
          const st = await getDocumentStatus(documentId);
          const phase = mapBackendStatusToPhase(st.status);
          setAttachments((prev) =>
            prev.map((a) =>
              a.localId === localId
                ? {
                    ...a,
                    phase,
                    status: st.status,
                    error: st.error_message || null,
                  }
                : a,
            ),
          );
          if (st.status === "ready") return;
          if (st.status === "failed" || st.status === "expired") return;
        } catch {
          return;
        }
      }
    },
    [],
  );

  const handleAttachFiles = useCallback(
    async (files: File[]) => {
      if (uploadingRef.current) return;
      setAttachError(null);

      const { accepted, rejected } = validateLocalFiles(files);
      if (rejected.length) {
        setAttachError(rejected.map((r) => `${r.name}: ${r.reason}`).join(" · "));
      }
      if (!accepted.length) return;

      const pending: AttachmentItem[] = accepted.map((file) => {
        const extension = extensionOf(file.name);
        return {
          localId: makeId("att"),
          file,
          name: file.name,
          size: file.size,
          extension,
          phase: "selected" as const,
          progress: 0,
          // Local blob URL only — never private storage paths.
          previewUrl: isImageExtension(extension)
            ? URL.createObjectURL(file)
            : undefined,
        };
      });
      setAttachments((prev) => [...prev, ...pending]);

      uploadingRef.current = true;
      setUploading(true);
      try {
        const convId = await syncServerConversation();
        if (!convId) {
          throw new Error(
            "Could not create a server conversation. Check your API key.",
          );
        }

        for (const item of pending) {
          if (!item.file) continue;
          setAttachments((prev) =>
            prev.map((a) =>
              a.localId === item.localId
                ? { ...a, phase: "uploading", progress: 0 }
                : a,
            ),
          );
          const created = await uploadDocuments({
            files: [item.file],
            scope: "chat",
            conversationId: convId,
            onProgress: (pct) => {
              setAttachments((prev) =>
                prev.map((a) =>
                  a.localId === item.localId
                    ? { ...a, progress: pct, phase: "uploading" }
                    : a,
                ),
              );
            },
          });
          const doc = created[0];
          if (!doc) continue;
          setAttachments((prev) =>
            prev.map((a) =>
              a.localId === item.localId
                ? {
                    ...a,
                    file: undefined,
                    documentId: doc.id,
                    phase: mapBackendStatusToPhase(doc.status),
                    status: doc.status,
                    progress: 100,
                  }
                : a,
            ),
          );
          if (doc.status !== "ready") {
            void pollAttachmentStatus(item.localId, doc.id);
          }
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : "Upload failed";
        setAttachError(message);
        setAttachments((prev) =>
          prev.map((a) =>
            pending.some((p) => p.localId === a.localId) &&
            (a.phase === "uploading" || a.phase === "selected")
              ? { ...a, phase: "failed", error: message }
              : a,
          ),
        );
      } finally {
        uploadingRef.current = false;
        setUploading(false);
      }
    },
    [pollAttachmentStatus, syncServerConversation],
  );

  /** Remove from current chat context only — does not delete server document. */
  function removeFromChat(localId: string) {
    setAttachments((prev) => {
      const target = prev.find((a) => a.localId === localId);
      if (target?.previewUrl) {
        URL.revokeObjectURL(target.previewUrl);
      }
      return prev.filter((a) => a.localId !== localId);
    });
  }

  /** Explicit server delete after confirmation. */
  async function deleteUploaded(localId: string) {
    const target = attachments.find((a) => a.localId === localId);
    if (!target?.documentId) {
      removeFromChat(localId);
      return;
    }
    const ok = window.confirm(
      `Permanently delete “${target.name}” from the server? This cannot be undone.`,
    );
    if (!ok) return;
    try {
      await deleteDocument(target.documentId);
      removeFromChat(localId);
    } catch (err) {
      setAttachError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  async function sendMessage(
    rawText: string,
    options?: { dryRun?: boolean; retry?: boolean },
  ) {
    const text = rawText.trim();
    if (!text || loading) return;

    if (hasBusyAttachments) {
      setAttachError(
        "Wait until attachments finish processing (Ready) before asking about them.",
      );
      return;
    }

    const dryRun = options?.dryRun ?? false;
    const retry = options?.retry ?? false;
    let conversation = ensureActiveConversation();

    if (retry) {
      const messages = [...conversation.messages];
      if (messages[messages.length - 1]?.error) messages.pop();
      if (
        messages[messages.length - 1]?.role === "user" &&
        messages[messages.length - 1]?.content === text
      ) {
        messages.pop();
      }
      conversation = { ...conversation, messages };
    }

    // Snapshot ready docs into the user message (history) before composer clear.
    // Reuses existing document IDs — does not re-upload.
    const messageAttachments = dryRun
      ? []
      : await snapshotReadyAttachments(attachments);
    const docIdsForSend = messageAttachments.length
      ? messageAttachments.map((a) => a.documentId)
      : [...readyDocIds];

    const userMessage: ChatMessage = {
      id: makeId("u"),
      role: "user",
      content: text,
      attachments: messageAttachments.length ? messageAttachments : undefined,
    };

    const priorHistory: HistoryTurn[] = conversation.messages
      .filter((message) => !message.error)
      .map((message) => ({
        role: message.role,
        content: message.content,
      }))
      .slice(-8);

    const withUser: Conversation = {
      ...conversation,
      title:
        conversation.messages.length === 0
          ? titleFromQuestion(text)
          : conversation.title,
      updatedAt: Date.now(),
      messages: [...conversation.messages, userMessage],
    };

    persist(withUser);
    setActiveId(withUser.id);
    setPendingRetry(text);
    setAttachError(null);

    setLoading(true);
    try {
      let serverId = withUser.serverId || null;
      const useUploads = docIdsForSend.length > 0;
      if (useUploads && !serverId) {
        serverId = await syncServerConversation();
      }

      const payload = await postChat({
        question: text,
        dryRun,
        history: dryRun ? [] : priorHistory,
        conversationId: serverId,
        documentIds: useUploads ? docIdsForSend : [],
        mode: useUploads ? "ask" : null,
      });

      const assistantMessage: ChatMessage = {
        id: makeId("a"),
        role: "assistant",
        content: dryRun
          ? `Preview hits for: “${text}”`
          : payload.answer || "No answer returned.",
        meta: payload,
      };
      const next: Conversation = {
        ...withUser,
        serverId: serverId || withUser.serverId,
        updatedAt: Date.now(),
        messages: [...withUser.messages, assistantMessage],
      };
      persist(next);
      setPendingRetry(null);
      // Clear composer text + pending chips only after successful submission.
      // Message history keeps attachment refs; server files are not deleted.
      if (!dryRun) {
        setDraft("");
        setAttachments((prev) => {
          for (const item of prev) {
            if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
          }
          return [];
        });
      } else {
        setDraft("");
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Request failed";
      const errorMessage: ChatMessage = {
        id: makeId("e"),
        role: "assistant",
        content: "",
        error: message,
      };
      const next: Conversation = {
        ...withUser,
        updatedAt: Date.now(),
        messages: [...withUser.messages, errorMessage],
      };
      persist(next);
    } finally {
      setLoading(false);
    }
  }

  function onDelete(id: string) {
    deleteConversation(id);
    setConversations((prev) => {
      const next = prev.filter((item) => item.id !== id);
      if (activeId === id) {
        setActiveId(next[0]?.id ?? null);
        setDraft("");
        setAttachments([]);
      }
      return next;
    });
  }

  const composer = (
    <MessageComposer
      value={draft}
      loading={loading}
      onChange={setDraft}
      onSubmit={() => void sendMessage(draft)}
      onPreviewHits={() => void sendMessage(draft, { dryRun: true })}
      onAttachFiles={(files) => void handleAttachFiles(files)}
      attachments={attachments}
      onRemoveFromChat={removeFromChat}
      onDeleteUploaded={(id) => void deleteUploaded(id)}
      readyCount={readyDocIds.length}
      attachDisabled={uploading}
      sticky={hasMessages}
    />
  );

  return (
    <div className={["shell", collapsed ? "shell--collapsed" : ""].join(" ")}>
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onNewChat={startNewChat}
        onSelect={(id) => {
          setActiveId(id);
          setAttachments([]);
          setAttachError(null);
        }}
        onDelete={onDelete}
        onToggleCollapse={() => setCollapsed((value) => !value)}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="main">
        <header className="topbar">
          <button
            type="button"
            className="icon-btn mobile-only"
            aria-label="Open sidebar"
            onClick={() => setMobileOpen(true)}
          >
            ☰
          </button>
          <div className="topbar-title">
            {hasMessages ? active?.title ?? "CA Agent" : "CA Agent"}
          </div>
          <div className="topbar-actions">
            <button
              type="button"
              className="ghost-btn"
              onClick={startNewChat}
              disabled={loading}
            >
              New chat
            </button>
          </div>
        </header>

        <FileDropzone
          className={[
            "stage",
            hasMessages ? "stage--chat" : "stage--welcome",
          ].join(" ")}
          disabled={loading || uploading}
          onDropFiles={(files) => void handleAttachFiles(files)}
        >
          {attachError ? (
            <p className="attach-banner-error" role="alert">
              {attachError}
            </p>
          ) : null}
          {!hasMessages ? (
            <div className="welcome-stage">
              <WelcomeScreen onPickSuggestion={setDraft} />
              {composer}
            </div>
          ) : (
            <>
              <ConversationView
                messages={active?.messages ?? []}
                loading={loading}
                onRetryLast={
                  pendingRetry
                    ? () => void sendMessage(pendingRetry, { retry: true })
                    : undefined
                }
              />
              {composer}
            </>
          )}
        </FileDropzone>
      </div>
    </div>
  );
}
