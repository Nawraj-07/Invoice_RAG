import { useEffect, useRef } from "react";

import type { ChatMessage as Message } from "../types";
import { ChatMessage } from "./ChatMessage";

type Props = {
  messages: Message[];
  loading: boolean;
  onRetryLast?: () => void;
};

function scrollElementToContainerTop(
  container: HTMLElement,
  target: HTMLElement,
) {
  const containerRect = container.getBoundingClientRect();
  const targetRect = target.getBoundingClientRect();
  const nextTop = container.scrollTop + (targetRect.top - containerRect.top);
  container.scrollTo({
    top: Math.max(0, nextTop),
    behavior: "smooth",
  });
}

export function ConversationView({ messages, loading, onRetryLast }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<HTMLDivElement | null>(null);
  const lastAnchoredKey = useRef<string | null>(null);

  const lastMessage = messages[messages.length - 1];
  const lastAssistant = [...messages]
    .reverse()
    .find((message) => message.role === "assistant");

  // Anchor once per new assistant turn (or its loading placeholder).
  const anchorKey = loading
    ? `loading:${lastMessage?.id ?? "pending"}`
    : lastAssistant
      ? `assistant:${lastAssistant.id}`
      : null;

  useEffect(() => {
    if (!anchorKey || anchorKey === lastAnchoredKey.current) return;

    const container = scrollRef.current;
    const target = anchorRef.current;
    if (!container || !target) return;

    lastAnchoredKey.current = anchorKey;
    // Wait a frame so the new message has been laid out.
    const frame = window.requestAnimationFrame(() => {
      scrollElementToContainerTop(container, target);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [anchorKey]);

  return (
    <div className="conversation">
      <div className="conversation-scroll" ref={scrollRef}>
        {messages.map((message, index) => {
          const isLastAssistant =
            !loading &&
            message.role === "assistant" &&
            message.id === lastAssistant?.id;

          return (
            <ChatMessage
              key={message.id}
              message={message}
              anchorRef={isLastAssistant ? anchorRef : undefined}
              onRetry={
                index === messages.length - 1 && message.error
                  ? onRetryLast
                  : undefined
              }
            />
          );
        })}
        {loading ? (
          <div className="bubble-row bubble-row--assistant" ref={anchorRef}>
            <div className="bubble-inner">
              <div className="bubble-role">CA Agent</div>
              <div className="typing">
                <span />
                <span />
                <span />
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
