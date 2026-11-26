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
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  meta?: ChatResponse | null;
  error?: string | null;
};

export type Conversation = {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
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
};

export function sourceLabel(value?: string | null): string {
  if (!value) return "Unknown";
  return SOURCE_LABELS[value] ?? value;
}
