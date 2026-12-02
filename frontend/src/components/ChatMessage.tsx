import { Ref, useState } from "react";

import { formatAnswerHtml } from "../formatAnswer";
import type { ChatMessage as Message } from "../types";
import { MessageAttachments } from "./MessageAttachments";
import { SourceReferences } from "./SourceReferences";

type Props = {
  message: Message;
  onRetry?: () => void;
  anchorRef?: Ref<HTMLDivElement>;
};

export function ChatMessage({ message, onRetry, anchorRef }: Props) {
  const [copied, setCopied] = useState(false);
  const isUser = message.role === "user";
  const attachments = message.attachments ?? [];

  async function copy() {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div
      ref={anchorRef}
      className={["bubble-row", isUser ? "bubble-row--user" : "bubble-row--assistant"].join(
        " ",
      )}
    >
      <div className="bubble-inner">
        <div className="bubble-role">{isUser ? "You" : "CA Agent"}</div>
        {isUser ? (
          <div className="bubble-user-block">
            {attachments.length ? (
              <MessageAttachments items={attachments} />
            ) : null}
            <div className="bubble-text">{message.content}</div>
          </div>
        ) : message.error ? (
          <div className="bubble-error">
            <p>{message.error}</p>
            {onRetry ? (
              <button type="button" className="ghost-btn" onClick={onRetry}>
                Retry
              </button>
            ) : null}
          </div>
        ) : (
          <>
            <div
              className="bubble-text answer-body"
              dangerouslySetInnerHTML={{
                __html: formatAnswerHtml(message.content),
              }}
            />
            {attachments.length ? (
              <MessageAttachments items={attachments} />
            ) : null}
            {message.meta ? <SourceReferences meta={message.meta} /> : null}
            <div className="bubble-actions">
              <button type="button" className="ghost-btn" onClick={() => void copy()}>
                {copied ? "Copied" : "Copy"}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
