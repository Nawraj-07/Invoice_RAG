export type Source = {
  relative_path?: string | null;
  page_number?: number | null;
  chunk_id?: number | null;
  score?: number | null;
};

export type WebSource = {
  title?: string | null;
  url?: string | null;
  domain?: string | null;
  snippet?: string | null;
  published_date?: string | null;
};

export type HistoryTurn = { role: "user" | "assistant"; content: string };

export type DomainContext = {
  domain_id?: string | null;
  domain_name?: string | null;
  topic_id?: string | null;
  topic_name?: string | null;
  confidence?: number;
  resolution_status?: string;
  resolution_reason?: string;
  matched_aliases?: string[];
  matched_keywords?: string[];
  matched_references?: string[];
  applied_retrieval_hints?: Record<string, unknown>;
  checklist_ids?: string[];
  calculation_handler_id?: string | null;
};

export type ChatResponse = {
  mode: string;
  question: string;
  hit_count: number;
  answer?: string;
  grounded?: boolean;
  model?: string;
  answer_type?: string;
  answer_source?: string;
  route?: string;
  confidence?: string;
  warnings?: string[];
  calculation_details?: Record<string, unknown>;
  usage?: {
    prompt_tokens?: number;
    completion_tokens?: number;
    total_tokens?: number;
    estimated_cost_usd?: number | null;
  };
  latency_ms?: number;
  sources?: Source[];
  web_sources?: WebSource[];
  hits?: Array<{
    score: number;
    relative_path?: string;
    page_number?: number;
    preview?: string;
  }>;
  /** Optional D4 domain intelligence metadata (backward compatible). */
  domain_context?: DomainContext | null;
  conversion_job_id?: number;
  conversion?: ConversionJobMeta;
};

/** Conversion job snapshot attached to chat meta (subset of API job). */
export type ConversionJobMeta = {
  id: number;
  status: string;
  current_stage: string;
  progress_percent: number;
  source_filename?: string | null;
  validation_status?: string | null;
  validation_summary?: {
    status?: string | null;
    warnings?: string[];
    warning_count?: number;
    transaction_count?: number | null;
    debit_count?: number | null;
    credit_count?: number | null;
    financial_status?: string | null;
    source_verification_status?: string | null;
    reconstruction_status?: string | null;
    normalization_confidence_status?: string | null;
    manual_review_required?: boolean;
    narration_review_count?: number | null;
    narration_reconstruction_count?: number | null;
  } | null;
  output?: {
    document_id: number;
    filename: string;
    size_bytes: number;
    download_path?: string;
  } | null;
  error_message?: string | null;
};

/** Persisted attachment refs shown inside a sent user message (localStorage-safe). */
export type MessageAttachment = {
  documentId: number;
  name: string;
  size: number;
  extension: string;
  /** Optional tiny data-URL thumbnail for images (survives refresh). */
  previewDataUrl?: string;
  /** When true, chip offers authenticated download. */
  downloadable?: boolean;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: ChatResponse | null;
  error?: string | null;
  /** Document chips rendered with this user turn (not re-uploaded). */
  attachments?: MessageAttachment[];
};

export type Conversation = {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
  /** Server UUID used for chat-scoped uploads (optional). */
  serverId?: string | null;
};

export const SOURCE_LABELS: Record<string, string> = {
  firm_documents: "Firm Documents",
  general_knowledge: "General Knowledge",
  conversational: "Conversation",
  web: "Current External Source",
  web_search: "Current External Source",
  hybrid: "Mixed Sources",
  mixed: "Mixed Sources",
  calculated: "Calculated Result",
  insufficient_evidence: "Insufficient Evidence",
  uploaded_documents: "Uploaded Documents",
  pdf_conversion: "PDF to Excel",
};

export function sourceLabel(value?: string | null): string {
  if (!value) return "Unknown";
  return SOURCE_LABELS[value] ?? value;
}
