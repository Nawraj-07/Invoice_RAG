import { ChangeEvent, DragEvent, useCallback, useEffect, useRef, useState } from "react";

import {
  ConversionJob,
  downloadDocument,
  getConversionJob,
  isTerminalJobStatus,
  listConversionJobs,
  stageLabel,
  startConversion,
} from "../conversionApi";
import {
  ensureServerConversation,
  uploadDocuments,
} from "../documentsApi";
import {
  UPLOAD_MAX_FILE_BYTES,
  formatBytes,
} from "../uploadConfig";
import { FileDropzone } from "./FileDropzone";

const PDF_XCEL_CONV_KEY = "ca_agent_pdf_xcel_conversation_id";

type Phase =
  | "idle"
  | "uploading"
  | "uploaded"
  | "starting"
  | "processing"
  | "done"
  | "error";

function validatePdfFile(file: File): string | null {
  const name = file.name || "";
  const lower = name.toLowerCase();
  if (!lower.endsWith(".pdf")) {
    return "Only PDF files are supported for PDF-Xcel.";
  }
  if (file.size <= 0) {
    return "The selected file is empty.";
  }
  if (file.size > UPLOAD_MAX_FILE_BYTES) {
    return `File exceeds the ${formatBytes(UPLOAD_MAX_FILE_BYTES)} upload limit.`;
  }
  return null;
}

function formatWhen(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function statusTone(status?: string | null): string {
  const s = (status || "").toLowerCase();
  if (s === "completed" || s === "passed") return "ok";
  if (s === "needs_review" || s === "warning") return "warn";
  if (s === "failed" || s === "cancelled") return "bad";
  return "neutral";
}

async function ensurePdfXcelConversation(): Promise<string> {
  try {
    const cached = sessionStorage.getItem(PDF_XCEL_CONV_KEY);
    if (cached) return cached;
  } catch {
    /* ignore */
  }
  const id = await ensureServerConversation("PDF-Xcel");
  if (!id) {
    throw new Error("Could not create a PDF-Xcel workspace conversation.");
  }
  try {
    sessionStorage.setItem(PDF_XCEL_CONV_KEY, id);
  } catch {
    /* ignore */
  }
  return id;
}

export function PdfXcelWorkspace() {
  const [file, setFile] = useState<File | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sourceDocId, setSourceDocId] = useState<number | null>(null);
  const [job, setJob] = useState<ConversionJob | null>(null);
  const [history, setHistory] = useState<ConversionJob[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [view, setView] = useState<"convert" | "history">("convert");
  const inputRef = useRef<HTMLInputElement>(null);
  const pollRef = useRef<number | null>(null);

  const clearPoll = useCallback(() => {
    if (pollRef.current != null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      // AUTH_REQUIRED=false: requests without a Bearer key use the local-dev user.
      const jobs = await listConversionJobs(50);
      setHistory(jobs);
    } catch (err) {
      setHistoryError(
        err instanceof Error ? err.message : "Could not load conversion history.",
      );
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshHistory();
    return () => clearPoll();
  }, [refreshHistory, clearPoll]);

  function selectFile(next: File | null) {
    setError(null);
    setNotice(null);
    setJob(null);
    setSourceDocId(null);
    setUploadPct(null);
    setPhase("idle");
    clearPoll();
    if (!next) {
      setFile(null);
      return;
    }
    const err = validatePdfFile(next);
    if (err) {
      setFile(null);
      setError(err);
      return;
    }
    setFile(next);
  }

  function onBrowse(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] || null;
    selectFile(chosen);
    event.target.value = "";
  }

  function onDropFiles(files: File[]) {
    if (!files.length) return;
    selectFile(files[0]);
  }

  async function runConversion() {
    if (!file) {
      setError("Select a PDF file first.");
      return;
    }
    const localErr = validatePdfFile(file);
    if (localErr) {
      setError(localErr);
      return;
    }

    setError(null);
    setNotice(null);
    setJob(null);
    clearPoll();

    try {
      setPhase("uploading");
      setUploadPct(0);
      const conversationId = await ensurePdfXcelConversation();
      const created = await uploadDocuments({
        files: [file],
        scope: "chat",
        conversationId,
        processingMode: "conversion",
        onProgress: (pct) => setUploadPct(pct),
      });
      const doc = created[0];
      if (!doc?.id) {
        throw new Error("Upload did not return a document id.");
      }
      setSourceDocId(doc.id);
      setPhase("starting");
      setUploadPct(100);

      const { job: started } = await startConversion({
        documentId: doc.id,
        conversationId,
        idempotencyKey: `pdf-xcel:${doc.id}`,
      });
      setJob(started);
      setPhase("processing");

      clearPoll();
      pollRef.current = window.setInterval(() => {
        void (async () => {
          try {
            const latest = await getConversionJob(started.id);
            setJob(latest);
            if (isTerminalJobStatus(latest.status)) {
              clearPoll();
              setPhase("done");
              void refreshHistory();
            }
          } catch (err) {
            clearPoll();
            setPhase("error");
            setError(
              err instanceof Error
                ? err.message
                : "Lost connection while checking conversion status.",
            );
          }
        })();
      }, 2000);
    } catch (err) {
      clearPoll();
      setPhase("error");
      setError(err instanceof Error ? err.message : "Conversion failed to start.");
    }
  }

  async function onDownload(jobRow: ConversionJob) {
    const out = jobRow.output;
    if (!out?.document_id) {
      setError("No Excel output is available for this job.");
      return;
    }
    try {
      await downloadDocument(out.document_id, out.filename || "converted.xlsx");
      setNotice(`Downloaded ${out.filename || "converted.xlsx"}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    }
  }

  const summary = job?.validation_summary;
  const canDownload =
    !!job?.output?.document_id &&
    (job.status === "completed" || job.status === "needs_review");
  const pretendsSuccess =
    job?.status === "completed" &&
    (job.validation_status === "passed" || job.validation_status == null);

  return (
    <div className="pdfxcel">
      <div className="pdfxcel-header">
        <div>
          <h1 className="pdfxcel-title">PDF-Xcel</h1>
          <p className="pdfxcel-sub">
            Convert bank statements and PDF tables to Excel locally. No AI inference
            on this path.
          </p>
        </div>
        <div className="pdfxcel-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            className={view === "convert" ? "pdfxcel-tab pdfxcel-tab--active" : "pdfxcel-tab"}
            aria-selected={view === "convert"}
            onClick={() => setView("convert")}
          >
            New conversion
          </button>
          <button
            type="button"
            role="tab"
            className={view === "history" ? "pdfxcel-tab pdfxcel-tab--active" : "pdfxcel-tab"}
            aria-selected={view === "history"}
            onClick={() => {
              setView("history");
              void refreshHistory();
            }}
          >
            History
          </button>
        </div>
      </div>

      {error ? (
        <p className="pdfxcel-alert pdfxcel-alert--error" role="alert">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="pdfxcel-alert pdfxcel-alert--ok" role="status">
          {notice}
        </p>
      ) : null}

      {view === "convert" ? (
        <>
          <section className="pdfxcel-card">
            <h2 className="pdfxcel-card-title">New conversion</h2>
            <p className="pdfxcel-hint">
              Supported: PDF only · Max size {formatBytes(UPLOAD_MAX_FILE_BYTES)} ·
              Output: Excel (.xlsx) · Document type: automatic · Processing: local
              deterministic extraction (conversion-only).
            </p>

            <FileDropzone
              disabled={phase === "uploading" || phase === "processing" || phase === "starting"}
              onDropFiles={onDropFiles}
              className="pdfxcel-drop"
            >
              <div
                className="pdfxcel-drop-inner"
                onDragOver={(e: DragEvent) => e.preventDefault()}
              >
                <p>Drag and drop a PDF here</p>
                <button
                  type="button"
                  className="ghost-btn"
                  disabled={phase === "uploading" || phase === "processing" || phase === "starting"}
                  onClick={() => inputRef.current?.click()}
                >
                  Browse files
                </button>
                <input
                  ref={inputRef}
                  type="file"
                  accept=".pdf,application/pdf"
                  hidden
                  onChange={onBrowse}
                />
              </div>
            </FileDropzone>

            {file ? (
              <div className="pdfxcel-file">
                <div>
                  <strong>{file.name}</strong>
                  <div className="pdfxcel-muted">{formatBytes(file.size)}</div>
                </div>
                <button
                  type="button"
                  className="ghost-btn"
                  disabled={phase === "uploading" || phase === "processing" || phase === "starting"}
                  onClick={() => selectFile(null)}
                >
                  Remove
                </button>
              </div>
            ) : (
              <p className="pdfxcel-empty">No file selected.</p>
            )}

            <div className="pdfxcel-actions">
              <button
                type="button"
                className="primary-btn"
                disabled={
                  !file ||
                  phase === "uploading" ||
                  phase === "starting" ||
                  phase === "processing"
                }
                onClick={() => void runConversion()}
              >
                Start conversion
              </button>
            </div>
          </section>

          <section className="pdfxcel-card">
            <h2 className="pdfxcel-card-title">Processing</h2>
            {phase === "idle" && !job ? (
              <p className="pdfxcel-empty">Start a conversion to see live status.</p>
            ) : (
              <ul className="pdfxcel-stages">
                <li className={phase !== "idle" ? "is-done" : ""}>
                  Uploading
                  {phase === "uploading" && uploadPct != null ? ` (${uploadPct}%)` : ""}
                </li>
                <li
                  className={
                    phase === "starting" ||
                    phase === "processing" ||
                    phase === "done" ||
                    sourceDocId
                      ? "is-done"
                      : ""
                  }
                >
                  File validation
                </li>
                <li
                  className={
                    job &&
                    ["inspecting", "extracting", "reconstructing", "validating", "generating"].includes(
                      job.current_stage,
                    ) ||
                    isTerminalJobStatus(job?.status)
                      ? "is-active"
                      : ""
                  }
                >
                  {job ? stageLabel(job.current_stage || job.status) : "Waiting for job…"}
                  {job && typeof job.progress_percent === "number"
                    ? ` · ${job.progress_percent}% (from server)`
                    : ""}
                </li>
                <li
                  className={
                    job?.status === "completed" || job?.status === "needs_review"
                      ? "is-done"
                      : job?.status === "failed"
                        ? "is-bad"
                        : ""
                  }
                >
                  {job?.status === "failed"
                    ? "Failed"
                    : job?.status === "needs_review"
                      ? "Completed — needs review"
                      : job?.status === "completed"
                        ? "Completed"
                        : "Completed"}
                </li>
              </ul>
            )}
            {job?.error_message ? (
              <p className="pdfxcel-alert pdfxcel-alert--error">{job.error_message}</p>
            ) : null}
          </section>

          <section className="pdfxcel-card">
            <h2 className="pdfxcel-card-title">Results</h2>
            {!job || !isTerminalJobStatus(job.status) ? (
              <p className="pdfxcel-empty">Results appear when the job finishes.</p>
            ) : (
              <div className="pdfxcel-results">
                <dl className="pdfxcel-dl">
                  <div>
                    <dt>Original PDF</dt>
                    <dd>{job.source_filename || file?.name || "—"}</dd>
                  </div>
                  <div>
                    <dt>Pages</dt>
                    <dd>{job.page_count ?? "—"}</dd>
                  </div>
                  <div>
                    <dt>Job status</dt>
                    <dd>
                      <span className={`pdfxcel-pill pdfxcel-pill--${statusTone(job.status)}`}>
                        {job.status}
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt>Validation</dt>
                    <dd>
                      <span
                        className={`pdfxcel-pill pdfxcel-pill--${statusTone(
                          job.validation_status || summary?.status,
                        )}`}
                      >
                        {job.validation_status || summary?.status || "—"}
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt>Transactions</dt>
                    <dd>{summary?.transaction_count ?? "—"}</dd>
                  </div>
                  <div>
                    <dt>Debits / Credits</dt>
                    <dd>
                      {summary?.debit_count ?? "—"} / {summary?.credit_count ?? "—"}
                    </dd>
                  </div>
                  <div>
                    <dt>Total withdrawals</dt>
                    <dd>{summary?.total_debits ?? "—"}</dd>
                  </div>
                  <div>
                    <dt>Total deposits</dt>
                    <dd>{summary?.total_credits ?? "—"}</dd>
                  </div>
                </dl>

                {summary?.warnings && summary.warnings.length > 0 ? (
                  <div className="pdfxcel-warnings">
                    <h3>Warnings / review notes</h3>
                    <ul>
                      {summary.warnings.slice(0, 12).map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                <div className="pdfxcel-actions">
                  {canDownload ? (
                    <button
                      type="button"
                      className="primary-btn"
                      onClick={() => void onDownload(job)}
                    >
                      {job.status === "needs_review" || !pretendsSuccess
                        ? "Download Excel (review required)"
                        : "Download Excel"}
                    </button>
                  ) : (
                    <p className="pdfxcel-hint">
                      Excel download is unavailable because conversion did not complete
                      successfully.
                    </p>
                  )}
                  <button
                    type="button"
                    className="ghost-btn"
                    onClick={() => {
                      setView("history");
                      void refreshHistory();
                    }}
                  >
                    View history
                  </button>
                </div>
              </div>
            )}
          </section>
        </>
      ) : (
        <section className="pdfxcel-card">
          <div className="pdfxcel-history-head">
            <h2 className="pdfxcel-card-title">Conversion history</h2>
            <button
              type="button"
              className="ghost-btn"
              disabled={historyLoading}
              onClick={() => void refreshHistory()}
            >
              Refresh
            </button>
          </div>
          {historyLoading ? (
            <p className="pdfxcel-empty">Loading…</p>
          ) : historyError ? (
            <p className="pdfxcel-alert pdfxcel-alert--error">{historyError}</p>
          ) : history.length === 0 ? (
            <p className="pdfxcel-empty">No conversion jobs yet.</p>
          ) : (
            <div className="pdfxcel-table-wrap">
              <table className="pdfxcel-table">
                <thead>
                  <tr>
                    <th>Filename</th>
                    <th>Uploaded</th>
                    <th>Status</th>
                    <th>Validation</th>
                    <th>Txns</th>
                    <th>Download</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((row) => (
                    <tr key={row.id}>
                      <td>{row.source_filename || `Document #${row.source_document_id}`}</td>
                      <td>{formatWhen(row.created_at)}</td>
                      <td>
                        <span className={`pdfxcel-pill pdfxcel-pill--${statusTone(row.status)}`}>
                          {row.status}
                        </span>
                      </td>
                      <td>{row.validation_status || "—"}</td>
                      <td>{row.validation_summary?.transaction_count ?? "—"}</td>
                      <td>
                        {row.output?.document_id ? (
                          <button
                            type="button"
                            className="ghost-btn"
                            onClick={() => void onDownload(row)}
                          >
                            Excel
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
