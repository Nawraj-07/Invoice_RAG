import { useCallback, useEffect, useMemo, useState } from "react";

import { postChat } from "./chatApi";
import { ConversationView } from "./components/ConversationView";
import { MessageComposer } from "./components/MessageComposer";
import { Sidebar } from "./components/Sidebar";
import { WelcomeScreen } from "./components/WelcomeScreen";
import {
  createEmptyConversation,
  deleteConversation,
  loadConversations,
  saveConversation,
  titleFromQuestion,
} from "./sessionHistory";
import type { ChatMessage, Conversation, HistoryTurn } from "./types";

function makeId(prefix: string) {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
}

export default function App() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [pendingRetry, setPendingRetry] = useState<string | null>(null);

  useEffect(() => {
    const stored = loadConversations();
    setConversations(stored);
    if (stored[0]) setActiveId(stored[0].id);
  }, []);

  const active = useMemo(
    () => conversations.find((item) => item.id === activeId) ?? null,
    [conversations, activeId],
  );

  const hasMessages = (active?.messages.length ?? 0) > 0;

  const persist = useCallback((conversation: Conversation) => {
    saveConversation(conversation);
    setConversations((prev) => {
      const others = prev.filter((item) => item.id !== conversation.id);
      return [conversation, ...others].sort((a, b) => b.updatedAt - a.updatedAt);
    });
  }, []);

  function startNewChat() {
    const next = createEmptyConversation();
    persist(next);
    setActiveId(next.id);
    setDraft("");
    setPendingRetry(null);
    setMobileOpen(false);
  }

  function ensureActiveConversation(): Conversation {
    if (active) return active;
    const next = createEmptyConversation();
    persist(next);
    setActiveId(next.id);
    return next;
  }

  async function sendMessage(
    rawText: string,
    options?: { dryRun?: boolean; retry?: boolean },
  ) {
    const text = rawText.trim();
    if (!text || loading) return;

    const dryRun = options?.dryRun ?? false;
    const retry = options?.retry ?? false;
    let conversation = ensureActiveConversation();

    // On retry, drop a trailing error bubble and avoid duplicating the user turn.
    if (retry) {
      const messages = [...conversation.messages];
      if (messages[messages.length - 1]?.error) messages.pop();
      if (
        messages[messages.length - 1]?.role === "user" &&
        messages[messages.length - 1]?.content === text
      ) {
        messages.pop();
      }
      conversation = { ...conversation, messages };
    }

    const userMessage: ChatMessage = {
      id: makeId("u"),
      role: "user",
      content: text,
    };

    const priorHistory: HistoryTurn[] = conversation.messages
      .filter((message) => !message.error)
      .map((message) => ({
        role: message.role,
        content: message.content,
      }))
      .slice(-8);

    const withUser: Conversation = {
      ...conversation,
      title:
        conversation.messages.length === 0
          ? titleFromQuestion(text)
          : conversation.title,
      updatedAt: Date.now(),
      messages: [...conversation.messages, userMessage],
    };

    persist(withUser);
    setActiveId(withUser.id);
    setDraft("");
    setPendingRetry(text);

    setLoading(true);
    try {
      const payload = await postChat({
        question: text,
        dryRun,
        history: dryRun ? [] : priorHistory,
      });

      const assistantMessage: ChatMessage = {
        id: makeId("a"),
        role: "assistant",
        content: dryRun
          ? `Preview hits for: “${text}”`
          : payload.answer || "No answer returned.",
        meta: payload,
      };
      const next: Conversation = {
        ...withUser,
        updatedAt: Date.now(),
        messages: [...withUser.messages, assistantMessage],
      };
      persist(next);
      setPendingRetry(null);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Request failed";
      const errorMessage: ChatMessage = {
        id: makeId("e"),
        role: "assistant",
        content: "",
        error: message,
      };
      const next: Conversation = {
        ...withUser,
        updatedAt: Date.now(),
        messages: [...withUser.messages, errorMessage],
      };
      persist(next);
    } finally {
      setLoading(false);
    }
  }

  function onDelete(id: string) {
    deleteConversation(id);
    setConversations((prev) => {
      const next = prev.filter((item) => item.id !== id);
      if (activeId === id) {
        setActiveId(next[0]?.id ?? null);
        setDraft("");
      }
      return next;
    });
  }

  return (
    <div className={["shell", collapsed ? "shell--collapsed" : ""].join(" ")}>
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onNewChat={startNewChat}
        onSelect={setActiveId}
        onDelete={onDelete}
        onToggleCollapse={() => setCollapsed((value) => !value)}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="main">
        <header className="topbar">
          <button
            type="button"
            className="icon-btn mobile-only"
            aria-label="Open sidebar"
            onClick={() => setMobileOpen(true)}
          >
            ☰
          </button>
          <div className="topbar-title">
            {hasMessages ? active?.title ?? "CA Agent" : "CA Agent"}
          </div>
          <button
            type="button"
            className="ghost-btn"
            onClick={startNewChat}
            disabled={loading}
          >
            New chat
          </button>
        </header>

        <div className={["stage", hasMessages ? "stage--chat" : "stage--welcome"].join(" ")}>
          {!hasMessages ? (
            <div className="welcome-stage">
              <WelcomeScreen onPickSuggestion={setDraft} />
              <MessageComposer
                value={draft}
                loading={loading}
                onChange={setDraft}
                onSubmit={() => void sendMessage(draft)}
                onPreviewHits={() => void sendMessage(draft, { dryRun: true })}
              />
            </div>
          ) : (
            <>
              <ConversationView
                messages={active?.messages ?? []}
                loading={loading}
                onRetryLast={
                  pendingRetry
                    ? () => void sendMessage(pendingRetry, { retry: true })
                    : undefined
                }
              />
              <MessageComposer
                value={draft}
                loading={loading}
                sticky
                onChange={setDraft}
                onSubmit={() => void sendMessage(draft)}
                onPreviewHits={() => void sendMessage(draft, { dryRun: true })}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
