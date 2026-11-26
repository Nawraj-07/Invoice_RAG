import { API_URL } from "./apiConfig";
import type { ChatResponse, HistoryTurn } from "./types";

export async function postChat(options: {
  question: string;
  dryRun?: boolean;
  history?: HistoryTurn[];
  limit?: number;
}): Promise<ChatResponse> {
  const response = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question: options.question,
      limit: options.limit ?? 3,
      dry_run: options.dryRun ?? false,
      history: options.history ?? [],
    }),
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed (${response.status})`);
  }

  return (await response.json()) as ChatResponse;
}
