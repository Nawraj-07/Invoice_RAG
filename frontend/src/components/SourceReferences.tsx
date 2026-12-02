import { useState } from "react";

import type { ChatResponse, ConversionJobMeta } from "../types";
import { sourceLabel } from "../types";

type Props = {
  meta: ChatResponse;
};

function conversionPresentation(job: ConversionJobMeta | undefined, meta: ChatResponse): {
  title: string;
  statusLabel: string;
  statusKind: "ok" | "warn" | "fail" | "progress";
} {
  const status = job?.status || "";
  const validation = job?.validation_status || job?.validation_summary?.status || meta.confidence;
  if (status === "failed" || status === "cancelled") {
    return {
      title: "PDF-Xcel | Conversion failed",
      statusLabel: "Conversion failed",
      statusKind: "fail",
    };
  }
  if (status === "needs_review" || validation === "needs_review") {
    return {
      title: "PDF-Xcel | Needs manual review",
      statusLabel: "Needs manual review",
      statusKind: "warn",
    };
  }
  if (
    status === "completed" &&
    (validation === "warning" ||
      job?.validation_summary?.manual_review_required ||
      (job?.validation_summary?.warning_count ?? 0) > 0)
  ) {
    return {
      title: "PDF-Xcel | Completed with warnings",
      statusLabel: "Completed with warnings",
      statusKind: "warn",
    };
  }
  if (status === "completed") {
    return {
      title: "PDF-Xcel | Conversion completed",
      statusLabel: "Conversion completed",
      statusKind: "ok",
    };
  }
  return {
    title: "PDF-Xcel | Conversion in progress",
    statusLabel: "Conversion in progress",
    statusKind: "progress",
  };
}

export function SourceReferences({ meta }: Props) {
  const [open, setOpen] = useState(false);
  const answerSource = meta.answer_source ?? meta.answer_type;
  const isConversion =
    answerSource === "pdf_conversion" ||
    meta.route === "pdf_conversion" ||
    Boolean(meta.conversion || meta.conversion_job_id);

  const hasFirm = (meta.sources?.length ?? 0) > 0;
  const hasWeb = (meta.web_sources?.length ?? 0) > 0;
  const hasCalc = Boolean(meta.calculation_details);
  const hasPreview = meta.mode === "dry_run" && (meta.hits?.length ?? 0) >= 0;
  const hasAnything =
    hasFirm ||
    hasWeb ||
    hasCalc ||
    hasPreview ||
    Boolean(answerSource) ||
    isConversion;

  if (!hasAnything) return null;

  if (isConversion) {
    const job = meta.conversion;
    const summary = job?.validation_summary;
    const presentation = conversionPresentation(job, meta);
    const warnings = summary?.warnings?.length
      ? summary.warnings
      : meta.warnings || [];

    return (
      <div className="source-panel">
        <div className="source-row">
          <span className="source-pill">{presentation.title}</span>
          <span
            className={[
              "source-meta",
              presentation.statusKind === "ok" ? "source-meta--ok" : "",
              presentation.statusKind === "warn" ? "source-meta--warn" : "",
              presentation.statusKind === "fail" ? "source-meta--fail" : "",
            ]
              .filter(Boolean)
              .join(" ")}
          >
            {presentation.statusLabel}
          </span>
          {typeof summary?.transaction_count === "number" ? (
            <span className="source-meta">
              {summary.transaction_count} transactions
            </span>
          ) : null}
          {job?.validation_status || summary?.status ? (
            <span className="source-meta">
              Validation: {job?.validation_status || summary?.status}
            </span>
          ) : null}
          {typeof summary?.warning_count === "number" && summary.warning_count > 0 ? (
            <span className="source-meta">
              {summary.warning_count} warning
              {summary.warning_count === 1 ? "" : "s"}
            </span>
          ) : null}
          <button
            type="button"
            className="linkish"
            onClick={() => setOpen((value) => !value)}
          >
            {open ? "Hide details" : "Show details"}
          </button>
        </div>

        {open ? (
          <div className="source-details">
            {warnings.length > 0 ? (
              <ul className="warn-list">
                {warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            ) : null}

            <div>
              <div className="detail-label">Conversion details</div>
              <ul>
                {job?.source_filename ? (
                  <li>Uploaded PDF: {job.source_filename}</li>
                ) : null}
                {job?.output?.filename ? (
                  <li>Generated Excel: {job.output.filename}</li>
                ) : null}
                {typeof summary?.transaction_count === "number" ? (
                  <li>Total transactions: {summary.transaction_count}</li>
                ) : null}
                {typeof summary?.debit_count === "number" ? (
                  <li>Debits: {summary.debit_count}</li>
                ) : null}
                {typeof summary?.credit_count === "number" ? (
                  <li>Credits: {summary.credit_count}</li>
                ) : null}
                {job?.validation_status || summary?.status ? (
                  <li>
                    Validation status: {job?.validation_status || summary?.status}
                  </li>
                ) : null}
                {typeof summary?.warning_count === "number" ? (
                  <li>Warnings: {summary.warning_count}</li>
                ) : null}
                {summary?.source_verification_status ? (
                  <li>
                    Source verification: {summary.source_verification_status}
                  </li>
                ) : null}
                {typeof summary?.narration_review_count === "number" ? (
                  <li>Narration review count: {summary.narration_review_count}</li>
                ) : null}
                {typeof summary?.narration_reconstruction_count === "number" ? (
                  <li>
                    Narration reconstructions:{" "}
                    {summary.narration_reconstruction_count}
                  </li>
                ) : null}
                {job?.status ? <li>Conversion status: {job.status}</li> : null}
                {summary?.financial_status ? (
                  <li>Financial validation: {summary.financial_status}</li>
                ) : null}
              </ul>
              <p className="muted tiny">
                Only fields returned by the conversion job are shown. Open the
                Validation Report sheet in Excel for the full audit trail.
              </p>
            </div>
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div className="source-panel">
      <div className="source-row">
        {answerSource ? (
          <span className="source-pill">{sourceLabel(answerSource)}</span>
        ) : null}
        {typeof meta.grounded === "boolean" ? (
          <span className="source-meta">
            {meta.grounded ? "Grounded in firm docs" : "Not firm-grounded"}
          </span>
        ) : null}
        <button
          type="button"
          className="linkish"
          onClick={() => setOpen((value) => !value)}
        >
          {open ? "Hide details" : "Show details"}
        </button>
      </div>

      {open ? (
        <div className="source-details">
          {meta.warnings && meta.warnings.length > 0 ? (
            <ul className="warn-list">
              {meta.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          ) : null}

          {hasFirm ? (
            <div>
              <div className="detail-label">Firm documents</div>
              <ul>
                {meta.sources!.map((source, index) => (
                  <li key={`${source.chunk_id ?? index}-${index}`}>
                    {source.relative_path ?? "unknown"}
                    {source.page_number != null
                      ? ` · p.${source.page_number}`
                      : ""}
                    {typeof source.score === "number"
                      ? ` · ${source.score.toFixed(3)}`
                      : ""}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {hasWeb ? (
            <div>
              <div className="detail-label">Internet research</div>
              <ul>
                {meta.web_sources!.map((source, index) => (
                  <li key={`${source.url ?? index}-${index}`}>
                    {source.url ? (
                      <a href={source.url} target="_blank" rel="noreferrer">
                        {source.title ?? source.url}
                      </a>
                    ) : (
                      (source.title ?? "Untitled")
                    )}
                    {source.domain ? ` · ${source.domain}` : ""}
                    {source.published_date
                      ? ` · ${source.published_date}`
                      : ""}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {hasCalc ? (
            <div>
              <div className="detail-label">Calculation</div>
              <pre className="calc-pre">
                {JSON.stringify(meta.calculation_details, null, 2)}
              </pre>
            </div>
          ) : null}

          {meta.mode === "dry_run" ? (
            <div>
              <div className="detail-label">
                Preview hits · route={meta.route ?? "—"} · hits=
                {meta.hit_count}
              </div>
              {(meta.hits?.length ?? 0) === 0 ? (
                <p className="muted">No firm retrieval for this route.</p>
              ) : (
                <ul>
                  {meta.hits!.map((hit, index) => (
                    <li key={`${hit.relative_path}-${index}`}>
                      {hit.relative_path} · p.{hit.page_number} ·{" "}
                      {hit.score.toFixed(3)}
                      {hit.preview ? ` — ${hit.preview}` : ""}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}

          <p className="muted tiny">
            {meta.model ? `model ${meta.model}` : ""}
            {typeof meta.latency_ms === "number"
              ? ` · ${meta.latency_ms}ms`
              : ""}
            {meta.usage?.total_tokens
              ? ` · ${meta.usage.total_tokens} tokens`
              : ""}
          </p>
        </div>
      ) : null}
    </div>
  );
}
