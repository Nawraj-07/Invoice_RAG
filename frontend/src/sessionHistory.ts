import type { Conversation } from "./types";

const STORAGE_KEY = "ca_agent_conversations_v1";
const LEGACY_STORAGE_KEY = "invoice_rag_conversations_v1";

function readAll(): Conversation[] {
  try {
    let raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      const legacy = localStorage.getItem(LEGACY_STORAGE_KEY);
      if (legacy) {
        localStorage.setItem(STORAGE_KEY, legacy);
        raw = legacy;
      }
    }
    if (!raw) return [];
    const parsed = JSON.parse(raw) as Conversation[];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item) => item && typeof item.id === "string");
  } catch {
    return [];
  }
}

function writeAll(items: Conversation[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
}

export function loadConversations(): Conversation[] {
  return readAll().sort((a, b) => b.updatedAt - a.updatedAt);
}

export function saveConversation(conversation: Conversation): void {
  const all = readAll().filter((item) => item.id !== conversation.id);
  all.push(conversation);
  writeAll(all);
}

export function deleteConversation(id: string): void {
  writeAll(readAll().filter((item) => item.id !== id));
}

export function createEmptyConversation(): Conversation {
  const now = Date.now();
  return {
    id: `c_${now}_${Math.random().toString(36).slice(2, 8)}`,
    title: "New chat",
    createdAt: now,
    updatedAt: now,
    messages: [],
  };
}

export function titleFromQuestion(question: string): string {
  const cleaned = question.trim().replace(/\s+/g, " ");
  if (cleaned.length <= 48) return cleaned || "New chat";
  return `${cleaned.slice(0, 45)}…`;
}
