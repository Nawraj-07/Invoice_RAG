import { ChangeEvent, useEffect, useMemo, useRef, useState } from "react";

import { getApiKey, setApiKey } from "../auth";
import {
  DocMode,
  DocumentDetails,
  UploadedDocument,
  createClient,
  deleteDocument,
  exportReport,
  getDocument,
  getDocumentStatus,
  listClients,
  listDocuments,
  uploadDocuments,
} from "../documentsApi";
import {
  ACCEPT_ATTR,
  PRIMARY_FORMATS_LABEL,
  UPLOAD_MAX_FILE_BYTES,
  formatBytes,
  validateLocalFiles,
} from "../uploadConfig";
import { DocumentStatusBadge } from "./DocumentStatusBadge";

type Props = {
  open: boolean;
  onClose: () => void;
  conversationId: string | null;
  serverConversationId: string | null;
  ensureServerConversation: () => Promise<string | null>;
  selectedIds: number[];
  onSelectedIdsChange: (ids: number[]) => void;
  mode: DocMode;
  onModeChange: (mode: DocMode) => void;
  scope: "chat" | "client";
  onScopeChange: (scope: "chat" | "client") => void;
  clientId: number | null;
  onClientIdChange: (id: number | null) => void;
  initialTab?: "list" | "upload";
};

const MODES: DocMode[] = ["ask", "summarise", "analyse", "compare", "risk"];

function extOf(name: string): string {
  const i = name.lastIndexOf(".");
  return i >= 0 ? name.slice(i + 1).toUpperCase() : "—";
}

function formatDate(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function DocumentsPanel({
  open,
  onClose,
  serverConversationId,
  ensureServerConversation,
  selectedIds,
  onSelectedIdsChange,
  mode,
  onModeChange,
  scope,
  onScopeChange,
  clientId,
  onClientIdChange,
  initialTab = "list",
}: Props) {
  const [docs, setDocs] = useState<UploadedDocument[]>([]);
  const [clients, setClients] = useState<Array<{ id: number; name: string }>>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [apiKeyDraft, setApiKeyDraft] = useState(getApiKey() || "");
  const [hasKey, setHasKey] = useState(Boolean(getApiKey()));
  const [tab, setTab] = useState<"list" | "upload">(initialTab);
  const [details, setDetails] = useState<DocumentDetails | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  async function refresh() {
    if (!getApiKey()) {
      setDocs([]);
      return;
    }
    try {
      const [documentRows, clientRows] = await Promise.all([
        listDocuments({
          scope,
          conversationId: scope === "chat" ? serverConversationId : null,
          clientId: scope === "client" ? clientId : null,
        }),
        listClients(),
      ]);
      setDocs(documentRows);
      setClients(clientRows);
      setError(null);

      // Keep selected ready docs; drop ids that vanished or are not ready
      const readyIds = new Set(
        documentRows.filter((d) => d.status === "ready").map((d) => d.id),
      );
      const nextSelected = selectedIds.filter((id) => readyIds.has(id));
      if (nextSelected.length !== selectedIds.length) {
        onSelectedIdsChange(nextSelected);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    }
  }

  useEffect(() => {
    if (!open) return;
    void refresh();
  }, [open, scope, serverConversationId, clientId]);

  useEffect(() => {
    if (!open) return;
    const timer = window.setInterval(() => {
      void refresh();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [open, scope, serverConversationId, clientId, selectedIds]);

  if (!open) return null;

  async function runUpload(files: File[]) {
    const { accepted, rejected } = validateLocalFiles(files);
    if (rejected.length) {
      setError(
        rejected.map((r) => `${r.name}: ${r.reason}`).join(" · "),
      );
    }
    if (!accepted.length) return;

    setBusy(true);
    setNotice(null);
    setUploadPct(0);
    try {
      let convId = serverConversationId;
      if (scope === "chat") {
        convId = (await ensureServerConversation()) || convId;
        if (!convId) {
          throw new Error(
            "Could not create a server conversation. Check your API key.",
          );
        }
      }
      if (scope === "client" && clientId == null) {
        throw new Error("Select or create a client before uploading.");
      }
      const created = await uploadDocuments({
        files: accepted,
        scope,
        conversationId: convId,
        clientId,
        onProgress: setUploadPct,
      });
      setNotice(
        `Uploaded ${created.length} file(s). Processing continues until status is Ready.`,
      );
      setTab("list");
      await refresh();
      // Poll new docs briefly
      for (const doc of created) {
        if (doc.status === "ready") continue;
        for (let i = 0; i < 8; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          const st = await getDocumentStatus(doc.id);
          if (st.status === "ready" || st.status === "failed") break;
        }
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
      setUploadPct(null);
    }
  }

  async function onUploadInput(event: ChangeEvent<HTMLInputElement>) {
    const files = event.target.files;
    if (!files?.length) return;
    await runUpload(Array.from(files));
    event.target.value = "";
  }

  function toggleDoc(id: number, status: string) {
    if (status !== "ready") return;
    if (selectedSet.has(id)) {
      onSelectedIdsChange(selectedIds.filter((x) => x !== id));
    } else {
      onSelectedIdsChange([...selectedIds, id]);
    }
  }

  async function onDelete(id: number, name: string) {
    const ok = window.confirm(
      `Delete “${name}”? This removes the upload and its processing data permanently.`,
    );
    if (!ok) return;
    setBusy(true);
    try {
      await deleteDocument(id);
      onSelectedIdsChange(selectedIds.filter((x) => x !== id));
      if (details?.document.id === id) setDetails(null);
      await refresh();
      setNotice("Document deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusy(false);
    }
  }

  async function onViewDetails(id: number) {
    setBusy(true);
    try {
      const data = await getDocument(id);
      setDetails(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load details");
    } finally {
      setBusy(false);
    }
  }

  async function onExport() {
    if (!selectedIds.length) {
      setError("Select ready documents to export.");
      return;
    }
    setBusy(true);
    try {
      const report = await exportReport({
        documentIds: selectedIds,
        mode,
        question: "Export analysis report for selected documents.",
        conversationId: scope === "chat" ? serverConversationId : null,
        clientId: scope === "client" ? clientId : null,
      });
      const blob = new Blob([report.content || ""], { type: "text/markdown" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ca-agent-report-${Date.now()}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="docs-panel" aria-label="Uploaded documents">
      <div className="docs-panel-header">
        <strong>Documents</strong>
        <button type="button" className="ghost-btn" onClick={onClose}>
          Close
        </button>
      </div>

      <div className="docs-tabs">
        <button
          type="button"
          className={tab === "list" ? "chip chip--active" : "chip"}
          onClick={() => setTab("list")}
        >
          My Documents
        </button>
        <button
          type="button"
          className={tab === "upload" ? "chip chip--active" : "chip"}
          onClick={() => setTab("upload")}
        >
          Upload
        </button>
      </div>

      <div className="docs-auth">
        <label className="docs-label" htmlFor="api-key-input">
          API key
        </label>
        <div className="docs-auth-row">
          <input
            id="api-key-input"
            type="password"
            value={apiKeyDraft}
            onChange={(e) => setApiKeyDraft(e.target.value)}
            placeholder="cak_…"
            autoComplete="off"
          />
          <button
            type="button"
            className="ghost-btn"
            onClick={() => {
              setApiKey(apiKeyDraft);
              setHasKey(Boolean(apiKeyDraft.trim()));
              void refresh();
            }}
          >
            Save
          </button>
        </div>
        {!hasKey ? (
          <p className="docs-hint">
            Document uploads require an API key (bootstrap via{" "}
            <code>POST /auth/bootstrap</code>).
          </p>
        ) : null}
      </div>

      <div className="docs-scope">
        <button
          type="button"
          className={scope === "chat" ? "chip chip--active" : "chip"}
          onClick={() => onScopeChange("chat")}
        >
          This chat
        </button>
        <button
          type="button"
          className={scope === "client" ? "chip chip--active" : "chip"}
          onClick={() => onScopeChange("client")}
        >
          Client
        </button>
      </div>

      {scope === "client" ? (
        <div className="docs-client-row">
          <select
            value={clientId ?? ""}
            onChange={(e) =>
              onClientIdChange(e.target.value ? Number(e.target.value) : null)
            }
          >
            <option value="">Select client…</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="ghost-btn"
            disabled={busy}
            onClick={() => {
              const name = window.prompt("Client name");
              if (!name?.trim()) return;
              void (async () => {
                setBusy(true);
                try {
                  const created = await createClient(name.trim());
                  onClientIdChange(created.id);
                  await refresh();
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Create failed");
                } finally {
                  setBusy(false);
                }
              })();
            }}
          >
            New
          </button>
        </div>
      ) : (
        <p className="docs-hint">
          Chat-scoped uploads are tied to this conversation after a server
          conversation is created.
        </p>
      )}

      <div className="docs-modes">
        {MODES.map((m) => (
          <button
            key={m}
            type="button"
            className={mode === m ? "chip chip--active" : "chip"}
            onClick={() => onModeChange(m)}
          >
            {m}
          </button>
        ))}
      </div>

      {tab === "upload" ? (
        <div
          className={[
            "docs-drop",
            dragOver ? "docs-drop--active" : "",
          ]
            .filter(Boolean)
            .join(" ")}
          onDragEnter={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragOver={(e) => e.preventDefault()}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const files = Array.from(e.dataTransfer.files || []);
            if (files.length) void runUpload(files);
          }}
        >
          <p className="docs-drop-title">Drag & drop files here</p>
          <p className="docs-hint">
            {PRIMARY_FORMATS_LABEL} (also PPTX, JSON, images). Max{" "}
            {formatBytes(UPLOAD_MAX_FILE_BYTES)} per file.
          </p>
          <button
            type="button"
            className="upload-btn"
            disabled={busy || !hasKey}
            onClick={() => fileInputRef.current?.click()}
          >
            {busy ? "Uploading…" : "Browse files"}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            accept={ACCEPT_ATTR}
            disabled={busy || !hasKey}
            onChange={(e) => void onUploadInput(e)}
          />
          {uploadPct != null ? (
            <div className="upload-progress" role="progressbar">
              <div
                className="upload-progress-bar"
                style={{ width: `${uploadPct}%` }}
              />
              <span className="upload-progress-label">{uploadPct}%</span>
            </div>
          ) : null}
        </div>
      ) : (
        <>
          <div className="docs-toolbar">
            <button
              type="button"
              className="ghost-btn"
              disabled={busy || !hasKey}
              onClick={() => void refresh()}
            >
              Refresh
            </button>
            <button
              type="button"
              className="ghost-btn"
              disabled={busy || !hasKey}
              onClick={() => setTab("upload")}
            >
              Upload
            </button>
          </div>

          <div className="docs-list">
            {docs.length === 0 ? (
              <div className="docs-empty">
                <p className="docs-hint">No documents in this scope yet.</p>
                <button
                  type="button"
                  className="upload-btn"
                  disabled={!hasKey}
                  onClick={() => setTab("upload")}
                >
                  Upload a document
                </button>
              </div>
            ) : (
              docs.map((doc) => (
                <div key={doc.id} className="docs-item">
                  <label className="docs-item-main">
                    <input
                      type="checkbox"
                      checked={selectedSet.has(doc.id)}
                      disabled={doc.status !== "ready"}
                      onChange={() => toggleDoc(doc.id, doc.status)}
                      title={
                        doc.status === "ready"
                          ? "Use in chat"
                          : "Available when Ready"
                      }
                    />
                    <span className="docs-item-body">
                      <span className="docs-item-name">
                        {doc.original_filename}
                      </span>
                      <span className="docs-item-meta">
                        <span>{extOf(doc.original_filename)}</span>
                        <span>{formatBytes(doc.size_bytes)}</span>
                        <span>{formatDate(doc.created_at)}</span>
                        {doc.client_id != null ? (
                          <span>Client #{doc.client_id}</span>
                        ) : (
                          <span>Chat scope</span>
                        )}
                      </span>
                      <DocumentStatusBadge status={doc.status} compact />
                      {doc.error_message ? (
                        <span className="docs-item-error">
                          {doc.error_message}
                        </span>
                      ) : null}
                    </span>
                  </label>
                  <div className="docs-item-actions">
                    <button
                      type="button"
                      className="ghost-btn"
                      title="View details"
                      onClick={() => void onViewDetails(doc.id)}
                    >
                      Details
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      title="Delete"
                      onClick={() =>
                        void onDelete(doc.id, doc.original_filename)
                      }
                    >
                      ×
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </>
      )}

      {details ? (
        <div className="docs-details">
          <div className="docs-details-header">
            <strong>Details</strong>
            <button
              type="button"
              className="ghost-btn"
              onClick={() => setDetails(null)}
            >
              Hide
            </button>
          </div>
          <p>
            <strong>{details.document.original_filename}</strong>
          </p>
          <p className="docs-hint">
            Status: {details.document.status}
            {details.document.classification
              ? ` · ${details.document.classification}`
              : ""}
            {details.document.page_count != null
              ? ` · ${details.document.page_count} pages`
              : ""}
          </p>
          {details.jobs?.length ? (
            <ul className="docs-jobs">
              {details.jobs.map((j) => (
                <li key={j.id}>
                  Job #{j.id}: {j.stage}/{j.status}
                  {j.error ? ` — ${j.error}` : ""}
                </li>
              ))}
            </ul>
          ) : (
            <p className="docs-hint">No processing jobs listed.</p>
          )}
        </div>
      ) : null}

      <button
        type="button"
        className="ghost-btn docs-export"
        disabled={busy || !selectedIds.length}
        onClick={() => void onExport()}
      >
        Export analysis
      </button>

      {notice ? <p className="docs-notice">{notice}</p> : null}
      {error ? <p className="docs-error">{error}</p> : null}
    </aside>
  );
}
