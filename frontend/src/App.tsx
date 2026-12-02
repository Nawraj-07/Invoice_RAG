import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { postChat } from "./chatApi";
import { ChatWorkspace } from "./components/ChatWorkspace";
import { ConversationView } from "./components/ConversationView";
import { DocumentsPanel } from "./components/DocumentsPanel";
import { FileDropzone } from "./components/FileDropzone";
import { MessageComposer } from "./components/MessageComposer";
import { PdfXcelWorkspace } from "./components/PdfXcelWorkspace";
import { Sidebar } from "./components/Sidebar";
import { WelcomeScreen } from "./components/WelcomeScreen";
import {
  friendlyChatError,
  getConversionJob,
  looksLikeConversionRequest,
} from "./conversionApi";
import {
  DocMode,
  deleteDocument,
  ensureServerConversation,
  getDocumentStatus,
  promoteDocumentToDi,
  uploadDocuments,
} from "./documentsApi";
import {
  AppRoute,
  navigate as navigateRoute,
  pathToRoute,
} from "./routing";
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
  const [activeRoute, setActiveRoute] = useState<AppRoute>(() =>
    pathToRoute(window.location.pathname),
  );
  const [docSelectedIds, setDocSelectedIds] = useState<number[]>([]);
  const [docMode, setDocMode] = useState<DocMode>("ask");
  const [docScope, setDocScope] = useState<"chat" | "client">("chat");
  const [docClientId, setDocClientId] = useState<number | null>(null);

  useEffect(() => {
    const stored = loadConversations();
    setConversations(stored);
    if (stored[0]) setActiveId(stored[0].id);
  }, []);

  useEffect(() => {
    const onPop = () => setActiveRoute(pathToRoute(window.location.pathname));
    window.addEventListener("popstate", onPop);
    // Normalize URL on first load (e.g. ensure /pdf-xcel sticks after refresh).
    const route = pathToRoute(window.location.pathname);
    if (route !== "chat" && window.location.pathname === "/") {
      navigateRoute(route, true);
    }
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  function goToRoute(route: AppRoute) {
    navigateRoute(route);
    setActiveRoute(route);
    setMobileOpen(false);
  }

  const active = useMemo(
    () => conversations.find((item) => item.id === activeId) ?? null,
    [conversations, activeId],
  );

  const hasMessages = (active?.messages.length ?? 0) > 0;

  const readyDocIds = useMemo(
    () =>
      attachments
        .filter(
          (a) =>
            a.documentId != null &&
            (a.phase === "ready" ||
              a.status === "stored" ||
              // Failed DI embed still leaves the PDF on disk for conversion.
              (a.phase === "failed" && a.extension === ".pdf")),
        )
        .map((a) => a.documentId as number),
    [attachments],
  );

  const draftWantsConversion = looksLikeConversionRequest(draft);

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
    goToRoute("chat");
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
          if (st.status === "ready" || st.status === "stored") return;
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
          // PDFs use conversion store-only (no OpenAI embeddings).
          // Convert starts on Send; Q&A can promote-to-DI later if needed.
          const processingMode =
            item.extension === ".pdf" || looksLikeConversionRequest(draft)
              ? "conversion"
              : "di";
          const created = await uploadDocuments({
            files: [item.file],
            scope: "chat",
            conversationId: convId,
            processingMode,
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
          // conversion-only ends at stored; DI continues polling until ready
          if (doc.status !== "ready" && doc.status !== "stored") {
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
    [draft, pollAttachmentStatus, syncServerConversation],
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

    const isConversion = looksLikeConversionRequest(text);

    // Conversion only needs the stored PDF bytes — DI embed Ready is not required.
    if (hasBusyAttachments && !isConversion) {
      setAttachError(
        "Wait until attachments finish processing (Ready) before asking about them.",
      );
      return;
    }
    if (isConversion && attachments.some((a) => a.phase === "uploading")) {
      setAttachError("Wait until the PDF finishes uploading before converting.");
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
    // For PDF→Excel, include failed DI PDFs (file remains on server).
    const messageAttachments = dryRun
      ? []
      : await snapshotReadyAttachments(attachments, {
          includeFailedPdfsForConversion: isConversion,
        });
    const docIdsForSend = messageAttachments.length
      ? messageAttachments.map((a) => a.documentId)
      : isConversion
        ? attachments
            .filter(
              (a) =>
                a.documentId != null &&
                a.extension === ".pdf" &&
                (a.phase === "ready" ||
                  a.phase === "failed" ||
                  a.status === "stored"),
            )
            .map((a) => a.documentId as number)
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

      // CRITICAL: PDF→Excel never promotes to DI / embeddings.
      // Ask-about-PDF only: promote stored conversion PDFs into DI (needs embeddings).
      if (!dryRun && useUploads && !isConversion) {
        for (const docId of docIdsForSend) {
          try {
            await promoteDocumentToDi(docId);
          } catch {
            /* already ready / in flight / no credits — chat will surface errors */
          }
        }
        for (let i = 0; i < 45; i++) {
          const statuses = await Promise.all(
            docIdsForSend.map((id) => getDocumentStatus(id).catch(() => null)),
          );
          const pending = statuses.some(
            (st) =>
              st &&
              st.status !== "ready" &&
              st.status !== "failed" &&
              st.status !== "expired",
          );
          if (!pending) break;
          await new Promise((r) => setTimeout(r, 2000));
        }
      }

      const payload = await postChat({
        question: text,
        dryRun,
        history: dryRun ? [] : priorHistory,
        conversationId: serverId,
        documentIds: useUploads ? docIdsForSend : [],
        // Conversion short-circuit must not force DI ask mode / embeddings.
        mode: useUploads && !isConversion ? "ask" : null,
      });

      let assistantMessage: ChatMessage = {
        id: makeId("a"),
        role: "assistant",
        content: dryRun
          ? `Preview hits for: “${text}”`
          : payload.answer || "No answer returned.",
        meta: payload,
      };
      let next: Conversation = {
        ...withUser,
        serverId: serverId || withUser.serverId,
        updatedAt: Date.now(),
        messages: [...withUser.messages, assistantMessage],
      };
      persist(next);

      // Poll local conversion job until terminal; update assistant message in place.
      const jobId = payload.conversion_job_id;
      if (!dryRun && payload.route === "pdf_conversion" && jobId) {
        for (let i = 0; i < 90; i++) {
          await new Promise((r) => setTimeout(r, 2000));
          try {
            const job = await getConversionJob(jobId);
            const stage = job.current_stage || job.status;
            const pct = job.progress_percent ?? 0;
            let content = `Conversion in progress — ${stage} (${pct}%).`;
            let attachmentsOut: ChatMessage["attachments"];
            if (job.status === "completed" || job.status === "needs_review") {
              const name = job.output?.filename || "converted.xlsx";
              const vStatus =
                job.validation_status || job.validation_summary?.status || "";
              const warnCount = job.validation_summary?.warning_count ?? 0;
              if (job.status === "needs_review" || vStatus === "needs_review") {
                content =
                  "PDF-Xcel conversion needs manual review. Your Excel file is ready — open the Validation Report sheet before relying on the figures.";
              } else if (vStatus === "warning" || warnCount > 0) {
                content =
                  "PDF-Xcel conversion completed with warnings. Your Excel file is ready — review the Validation Report and Source Verification sheets.";
              } else {
                content =
                  "PDF-Xcel conversion completed. Your Excel file is ready.";
              }
              if (job.output?.document_id) {
                attachmentsOut = [
                  {
                    documentId: job.output.document_id,
                    name,
                    size: job.output.size_bytes || 0,
                    extension: ".xlsx",
                    downloadable: true,
                  },
                ];
              }
            } else if (job.status === "failed" || job.status === "cancelled") {
              content =
                job.error_message ||
                "PDF-Xcel conversion failed. Some pages contain complex or unreadable tables. Please review the conversion report.";
            }
            assistantMessage = {
              ...assistantMessage,
              content,
              attachments: attachmentsOut,
              meta: {
                ...payload,
                conversion: job,
                conversion_job_id: jobId,
              },
            };
            next = {
              ...next,
              updatedAt: Date.now(),
              messages: [...withUser.messages, assistantMessage],
            };
            persist(next);
            if (
              job.status === "completed" ||
              job.status === "needs_review" ||
              job.status === "failed" ||
              job.status === "cancelled"
            ) {
              break;
            }
          } catch {
            break;
          }
        }
      }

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
      const raw = err instanceof Error ? err.message : "Request failed";
      const message = friendlyChatError(raw, {
        conversionIntent: looksLikeConversionRequest(text),
      });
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
      conversionIntent={draftWantsConversion}
      sticky={hasMessages}
    />
  );

  const topbarTitle =
    activeRoute === "pdf-xcel"
      ? "PDF-Xcel"
      : activeRoute === "documents"
        ? "Documents"
        : "Chatbot";

  return (
    <div className={["shell", "shell--chat-ui", collapsed ? "shell--collapsed" : ""].join(" ")}>
      <Sidebar
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        activeRoute={activeRoute}
        onNavigate={goToRoute}
        onToggleCollapse={() => setCollapsed((value) => !value)}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="main">
        {activeRoute !== "chat" ? (
          <header className="topbar">
            <button
              type="button"
              className="icon-btn mobile-only"
              aria-label="Open sidebar"
              onClick={() => setMobileOpen(true)}
            >
              ☰
            </button>
            <div className="topbar-title">{topbarTitle}</div>
          </header>
        ) : (
          <header className="topbar topbar--chat-mobile">
            <button
              type="button"
              className="icon-btn mobile-only"
              aria-label="Open sidebar"
              onClick={() => setMobileOpen(true)}
            >
              ☰
            </button>
            <div className="topbar-title mobile-only">{topbarTitle}</div>
          </header>
        )}

        {activeRoute === "pdf-xcel" ? (
          <div className="stage stage--workspace">
            <PdfXcelWorkspace />
          </div>
        ) : activeRoute === "documents" ? (
          <div className="stage stage--workspace stage--documents">
            <DocumentsPanel
              open
              onClose={() => goToRoute("chat")}
              conversationId={activeId}
              serverConversationId={active?.serverId ?? null}
              ensureServerConversation={syncServerConversation}
              selectedIds={docSelectedIds}
              onSelectedIdsChange={setDocSelectedIds}
              mode={docMode}
              onModeChange={setDocMode}
              scope={docScope}
              onScopeChange={setDocScope}
              clientId={docClientId}
              onClientIdChange={setDocClientId}
              initialTab="list"
            />
          </div>
        ) : (
          <ChatWorkspace
            conversations={conversations}
            activeId={activeId}
            attachments={attachments}
            attachError={attachError}
            uploading={uploading}
            loading={loading}
            onNewChat={startNewChat}
            onSelectConversation={(id) => {
              setActiveId(id);
              setAttachments([]);
              setAttachError(null);
              goToRoute("chat");
            }}
            onDeleteConversation={onDelete}
            onUploadFiles={(files) => void handleAttachFiles(files)}
          >
            <FileDropzone
              className={[
                "stage",
                "stage--in-pane",
                hasMessages ? "stage--chat" : "stage--welcome",
              ].join(" ")}
              disabled={loading || uploading}
              onDropFiles={(files) => void handleAttachFiles(files)}
            >
              {!hasMessages ? (
                <div className="welcome-stage">
                  <WelcomeScreen
                    onPickSuggestion={(text) => {
                      setDraft(text);
                    }}
                  />
                  {composer}
                </div>
              ) : (
                <>
                  <div className="chat-pane-banner chat-pane-banner--compact">
                    <div>
                      <h2 className="chat-pane-title">CA practice intelligence</h2>
                      <p className="chat-pane-sub">
                        {active?.title ?? "Conversation"}
                      </p>
                    </div>
                  </div>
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
          </ChatWorkspace>
        )}
      </div>
    </div>
  );
}
