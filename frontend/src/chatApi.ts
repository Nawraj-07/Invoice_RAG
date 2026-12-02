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
    let message = detail || `Request failed (${response.status})`;
    try {
      const json = JSON.parse(detail) as { detail?: unknown };
      if (typeof json.detail === "string" && json.detail.trim()) {
        message = json.detail;
      }
    } catch {
      /* keep raw text */
    }
    throw new Error(message);
  }

  return (await response.json()) as ChatResponse;
}

/** Optional SSE consumer for POST /chat/stream (progressive paint). */
export async function postChatStream(
  options: {
    question: string;
    history?: HistoryTurn[];
    limit?: number;
  },
  handlers: {
    onMeta?: (meta: Record<string, unknown>) => void;
    onToken?: (text: string) => void;
    onDone?: () => void;
    onError?: (message: string) => void;
  } = {}
): Promise<void> {
  const response = await fetch(`${API_URL}/chat/stream`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({
      question: options.question,
      limit: options.limit ?? 3,
      dry_run: false,
      history: options.history ?? [],
    }),
  });
  if (!response.ok || !response.body) {
    const detail = await response.text();
    handlers.onError?.(detail || `Stream failed (${response.status})`);
    return;
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";
    for (const part of parts) {
      const lines = part.split("\n");
      let event = "message";
      let data = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) continue;
      try {
        const parsed = JSON.parse(data) as Record<string, unknown>;
        if (event === "meta") handlers.onMeta?.(parsed);
        else if (event === "token" && typeof parsed.text === "string") {
          handlers.onToken?.(parsed.text);
        } else if (event === "done") handlers.onDone?.();
        else if (event === "error") {
          handlers.onError?.(String(parsed.detail || "stream error"));
        }
      } catch {
        /* ignore malformed chunk */
      }
    }
  }
}
