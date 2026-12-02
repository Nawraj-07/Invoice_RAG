import { API_URL } from "./apiConfig";
import { authHeaders, getApiKey } from "./auth";

export type ConversionValidationSummary = {
  status?: string | null;
  warnings?: string[];
  warning_count?: number;
  checks?: Array<Record<string, unknown>>;
  transaction_count?: number | null;
  debit_count?: number | null;
  credit_count?: number | null;
  total_debits?: string | null;
  total_credits?: string | null;
  financial_status?: string | null;
  source_verification_status?: string | null;
  reconstruction_status?: string | null;
  normalization_confidence_status?: string | null;
  manual_review_required?: boolean;
  narration_review_count?: number | null;
  narration_reconstruction_count?: number | null;
  dimensions?: Record<string, string> | null;
};

export type ConversionJob = {
  id: number;
  status: string;
  current_stage: string;
  progress_percent: number;
  source_document_id: number;
  source_filename?: string | null;
  output_document_id?: number | null;
  conversation_id?: string | null;
  validation_status?: string | null;
  validation_summary?: ConversionValidationSummary | null;
  error_code?: string | null;
  error_message?: string | null;
  page_count?: number | null;
  text_pages?: number | null;
  scanned_pages?: number | null;
  retry_count?: number;
  celery_task_id?: string | null;
  created_at?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  expires_at?: string | null;
  output?: {
    document_id: number;
    filename: string;
    mime_type: string;
    size_bytes: number;
    download_path: string;
  } | null;
};

async function parseError(response: Response): Promise<string> {
  const text = await response.text();
  try {
    const json = JSON.parse(text) as { detail?: string };
    if (json.detail) return String(json.detail);
  } catch {
    /* ignore */
  }
  return text || `Request failed (${response.status})`;
}

export async function startConversion(options: {
  documentId: number;
  conversationId?: string | null;
  idempotencyKey?: string;
}): Promise<{ created: boolean; job: ConversionJob }> {
  const response = await fetch(`${API_URL}/conversions`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({
      document_id: options.documentId,
      conversation_id: options.conversationId || null,
      idempotency_key: options.idempotencyKey || null,
    }),
  });
  if (!response.ok) throw new Error(await parseError(response));
  const data = (await response.json()) as { created: boolean; job: ConversionJob };
  return { created: data.created, job: data.job };
}

export async function getConversionJob(jobId: number): Promise<ConversionJob> {
  const response = await fetch(`${API_URL}/conversions/${jobId}`, {
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as ConversionJob;
}

export async function listConversionJobs(limit = 50): Promise<ConversionJob[]> {
  const response = await fetch(`${API_URL}/conversions?limit=${limit}`, {
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as ConversionJob[];
}

export async function cancelConversion(jobId: number): Promise<ConversionJob> {
  const response = await fetch(`${API_URL}/conversions/${jobId}/cancel`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as ConversionJob;
}

export async function listConversionAttachments(
  conversationId: string,
): Promise<
  Array<{
    document_id: number;
    filename?: string | null;
    conversion_job_id?: number | null;
  }>
> {
  const response = await fetch(
    `${API_URL}/conversations/${conversationId}/conversion_attachments`,
    { headers: authHeaders() },
  );
  if (!response.ok) throw new Error(await parseError(response));
  return (await response.json()) as Array<{
    document_id: number;
    filename?: string | null;
    conversion_job_id?: number | null;
  }>;
}

export async function downloadDocument(
  documentId: number,
  filename?: string,
): Promise<void> {
  const response = await fetch(`${API_URL}/documents/${documentId}/download`, {
    headers: authDownloadHeaders(),
  });
  if (!response.ok) {
    if (response.status === 410) {
      throw new Error("This Excel file has expired and is no longer available.");
    }
    throw new Error(await parseError(response));
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename || `document-${documentId}`;
  a.click();
  URL.revokeObjectURL(url);
}

/**
 * Mirror backend multilingual conversion intent (intent.py).
 * Supported: en, hi (Devanagari), hi-Latn (Hinglish), es, fr, ar — phrase patterns only.
 */
export function looksLikeConversionRequest(text: string): boolean {
  const q = (text || "").normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();
  if (!q || q.length > 2000) return false;

  const qaBlock =
    /\b(summarise|summarize|analyse|analyze|compare|explain|describe)\b|what\s+is\s+(written\s+)?in|tell\s+me\s+about|ask\s+about|questions?\s+about|what\s+is\s+excel\s+used\s+for|kya\s+likha|क्या\s*लिखा/i.test(
      q,
    );

  const phrases: RegExp[] = [
    // English
    /\bconvert\s+(this\s+)?(pdf|document|file|statement)?\s*(to|into)\s+(excel|xcel|xlsx|spreadsheet)\b/i,
    /\bconvert\s+to\s+(excel|xcel|xlsx|spreadsheet)\b/i,
    /\bpdf\s+to\s+(excel|xcel|xlsx)\b/i,
    /\b(file|document|statement|pdf)\s+to\s+(excel|xcel|xlsx|spreadsheet)\b/i,
    /\bexport\s+(this\s+)?(pdf|tables?|file)\s+to\s+(excel|xcel|xlsx)\b/i,
    /\bextract\s+(all\s+)?tables?\b/i,
    /\bmake\s+(an?\s+)?(excel|xcel)\s+(from|of)\s+(this\s+)?pdf\b/i,
    /\bchange\s+(this\s+)?(pdf|file)\s+(to|into)\s+(excel|xcel|xlsx)\b/i,
    // Hinglish
    /(iss?|is|ye|yeh|isko)?.{0,10}(file|pdf|document|statement).{0,40}(excel|xcel|xlsx).{0,30}(convert|konvert|badal|bana|nikal).{0,20}(karo|kro|kardo|do)?/i,
    /(file|pdf).{0,20}(excel|xcel|xlsx)\s*(mein|me|m|main)\s*(convert|konvert|badal)/i,
    /(pdf|file|statement).{0,20}se\s+(excel|xcel|xlsx)\s+(bana|banao)/i,
    /\b(excel|xcel|xlsx)\s+(banao|bana|chahiye)\b/i,
    /(file|pdf|document|statement)\s+to\s+(excel|xcel|xlsx).{0,20}convert/i,
    // Hindi Devanagari
    /(इस|ये)?.{0,6}(pdf|पीडीएफ|फाइल|फ़ाइल|दस्तावेज़|दस्तावेज).{0,40}(excel|एक्सेल|xlsx).{0,30}(बदल|कन्वर्ट|कनवर्ट|बना|निकाल|चाहिए)/i,
    /(pdf|पीडीएफ|फाइल).{0,20}(excel|एक्सेल).{0,15}(में|मे)\s*(बदल|कन्वर्ट|बना|निकाल)/i,
    // Spanish / French / Arabic
    /convertir\s+(este\s+|el\s+|ce\s+|le\s+)?(pdf|archivo|fichier|documento)\s+(a|en)\s+(excel|xlsx)/i,
    /haz\s+(este\s+)?pdf\s+a\s+excel/i,
    /transformer\s+(ce\s+|le\s+)?(pdf|fichier)\s+en\s+(excel|xlsx)/i,
    /exporter\s+(ce\s+|le\s+)?(pdf|fichier)\s+en\s+(excel|xlsx)/i,
    /حو[ّ]?ل\s+(ملف\s+)?pdf\s+(إلى|الى)\s*(excel|إكسل|اكسل|xlsx)/i,
    /تحويل\s+(ملف\s+)?pdf\s+(إلى|الى)\s*(excel|إكسل|اكسل|xlsx)/i,
  ];

  if (phrases.some((re) => re.test(q))) {
    if (qaBlock && !/\b(convert|export|extract|badal|bana|حو|تحويل|convertir)\b/i.test(q)) {
      return false;
    }
    return true;
  }

  // Structural: document + spreadsheet + convert verb
  const hasDoc =
    /(pdf|file|document|statement|archivo|fichier|documento|ملف|फाइल|फ़ाइल|दस्तावेज|दस्तावेज़|पीडीएफ)/i.test(
      q,
    );
  const hasSheet = /(excel|xcel|xlsx|spreadsheet|एक्सेल|إكسل|اكسل)/i.test(q);
  const hasVerb =
    /(convert|konvert|export|extract|badal|bana|banao|nikal|chahiye|convertir|transformer|exporter|haz|حول|حوّل|تحويل|बदल|कन्वर्ट|बना|निकाल|चाहिए)/i.test(
      q,
    );
  if (hasDoc && hasSheet && hasVerb) {
    if (qaBlock && !/\b(convert|export|extract|badal|bana|حو|تحويل|convertir)\b/i.test(q)) {
      return false;
    }
    return true;
  }
  if (hasDoc && hasSheet && /\b(to|into|a|en|إلى|الى|में|मे|m|mein|main)\b/i.test(q)) {
    return !qaBlock;
  }
  return false;
}

/** User-facing message for chat/conversion failures — never dump raw JSON. */
export function friendlyChatError(
  raw: string,
  options?: { conversionIntent?: boolean },
): string {
  const text = (raw || "").trim();
  let detail = text;
  try {
    const parsed = JSON.parse(text) as { detail?: unknown };
    if (typeof parsed.detail === "string") detail = parsed.detail;
  } catch {
    const m = text.match(/"detail"\s*:\s*"((?:\\.|[^"\\])*)"/);
    if (m) detail = m[1].replace(/\\"/g, '"');
  }
  const lower = detail.toLowerCase();

  if (
    options?.conversionIntent ||
    lower.includes("embedding credits") ||
    lower.includes("insufficient_quota") ||
    lower.includes("credit_balance_exhausted")
  ) {
    if (
      lower.includes("embedding") ||
      lower.includes("openai") ||
      lower.includes("quota") ||
      lower.includes("credit")
    ) {
      return options?.conversionIntent
        ? "We couldn't start PDF→Excel conversion through the chat pipeline. Please try again, or use the PDF-Xcel workspace. Conversion itself does not need OpenAI credits."
        : "Document Q&A needs embedding credits right now. For PDF→Excel, ask to convert the PDF (local, no embeddings) or use the PDF-Xcel tab.";
    }
  }
  if (lower.includes("exactly one pdf")) {
    return "Please attach exactly one PDF file to convert.";
  }
  if (lower.includes("missing_pdf") || lower.includes("attach exactly one pdf")) {
    return "Please attach a PDF file to convert.";
  }
  if (lower.includes("authorization") || lower.includes("api key")) {
    return "Please sign in with a valid API key and try again.";
  }
  // Strip obvious JSON wrappers for display
  if (detail.startsWith("{") && detail.includes("detail")) {
    return "Something went wrong while processing your request. Please try again.";
  }
  return detail || "Request failed. Please try again.";
}

export function authDownloadHeaders(): HeadersInit {
  const key = getApiKey();
  return key ? { Authorization: `Bearer ${key}` } : {};
}

/** Map backend stage to accountant-facing labels (no invented progress). */
export function stageLabel(stage: string | null | undefined): string {
  const s = (stage || "").toLowerCase();
  switch (s) {
    case "queued":
      return "Queued";
    case "inspecting":
      return "Inspecting PDF";
    case "extracting":
      return "Extracting text/tables";
    case "reconstructing":
      return "Reconstructing transactions";
    case "validating":
      return "Validating financial data";
    case "generating":
      return "Generating Excel";
    case "completed":
      return "Completed";
    case "needs_review":
      return "Completed — needs review";
    case "failed":
      return "Failed";
    case "cancelled":
      return "Cancelled";
    default:
      return stage || "Processing";
  }
}

export function isTerminalJobStatus(status: string | null | undefined): boolean {
  const s = (status || "").toLowerCase();
  return (
    s === "completed" ||
    s === "needs_review" ||
    s === "failed" ||
    s === "cancelled"
  );
}
