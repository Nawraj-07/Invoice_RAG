import { useState } from "react";

import type { ChatResponse } from "../types";
import { sourceLabel } from "../types";

type Props = {
  meta: ChatResponse;
};

export function SourceReferences({ meta }: Props) {
  const [open, setOpen] = useState(false);
  const answerSource = meta.answer_source ?? meta.answer_type;
  const hasFirm = (meta.sources?.length ?? 0) > 0;
  const hasWeb = (meta.web_sources?.length ?? 0) > 0;
  const hasCalc = Boolean(meta.calculation_details);
  const hasPreview = meta.mode === "dry_run" && (meta.hits?.length ?? 0) >= 0;
  const hasAnything =
    hasFirm || hasWeb || hasCalc || hasPreview || Boolean(answerSource);

  if (!hasAnything) return null;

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
