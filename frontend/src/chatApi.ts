import { API_URL } from "./apiConfig";
import { authHeaders } from "./auth";
import type { ChatResponse, HistoryTurn } from "./types";
import type { DocMode } from "./documentsApi";

export async function postChat(options: {
  question: string;
  dryRun?: boolean;
  history?: HistoryTurn[];
  limit?: number;
  conversationId?: string | null;
  documentIds?: number[];
  clientId?: number | null;
  mode?: DocMode | null;
}): Promise<ChatResponse> {
  const body: Record<string, unknown> = {
    question: options.question,
    limit: options.limit ?? 3,
    dry_run: options.dryRun ?? false,
    history: options.history ?? [],
  };
  if (options.conversationId) body.conversation_id = options.conversationId;
  if (options.documentIds?.length) body.document_ids = options.documentIds;
  if (options.clientId != null) body.client_id = options.clientId;
  if (options.mode && options.documentIds?.length) body.mode = options.mode;

  const response = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed (${response.status})`);
  }

  return (await response.json()) as ChatResponse;
}
