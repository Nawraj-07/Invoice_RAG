import {
  ChangeEvent,
  FormEvent,
  KeyboardEvent,
  useEffect,
  useRef,
} from "react";

import type { AttachmentItem } from "../uploadConfig";
import { AttachmentButton } from "./AttachmentButton";
import { AttachmentPreview } from "./AttachmentPreview";

type Props = {
  value: string;
  loading: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onPreviewHits?: () => void;
  onAttachFiles?: (files: File[]) => void;
  attachments?: AttachmentItem[];
  onRemoveFromChat?: (localId: string) => void;
  onDeleteUploaded?: (localId: string) => void;
  sticky?: boolean;
  readyCount?: number;
  attachDisabled?: boolean;
  conversionIntent?: boolean;
};

export function MessageComposer({
  value,
  loading,
  onChange,
  onSubmit,
  onPreviewHits,
  onAttachFiles,
  attachments = [],
  onRemoveFromChat,
  onDeleteUploaded,
  sticky = false,
  readyCount = 0,
  attachDisabled = false,
  conversionIntent = false,
}: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [value]);

  function handleSubmit(event?: FormEvent) {
    event?.preventDefault();
    if (loading || !value.trim()) return;
    onSubmit();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      handleSubmit();
    }
  }

  return (
    <form
      className={["composer", sticky ? "composer--sticky" : ""].join(" ")}
      onSubmit={handleSubmit}
    >
      <div className="composer-box">
        {attachments.length && onRemoveFromChat ? (
          <AttachmentPreview
            items={attachments}
            onRemoveFromChat={onRemoveFromChat}
            onDeleteUploaded={onDeleteUploaded}
            variant="inline"
            conversionIntent={conversionIntent}
          />
        ) : null}

        <div className="composer-row">
          {onAttachFiles ? (
            <div className="composer-attach">
              <AttachmentButton
                disabled={loading || attachDisabled}
                onFiles={onAttachFiles}
              />
            </div>
          ) : null}
          <textarea
            ref={ref}
            value={value}
            onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
              onChange(event.target.value)
            }
            onKeyDown={onKeyDown}
            placeholder="Ask about tax, audit, or draft a client email..."
            rows={1}
            disabled={loading}
            aria-label="Message"
          />
          <div className="composer-actions">
            {onPreviewHits ? (
              <button
                type="button"
                className="ghost-btn"
                disabled={loading || !value.trim()}
                onClick={onPreviewHits}
                title="Preview retrieval hits without generating an answer"
              >
                Preview
              </button>
            ) : null}
            <button
              type="submit"
              className="send-btn"
              disabled={loading || !value.trim()}
              aria-label="Send message"
              title="Send"
            >
              {loading ? (
                <span className="spinner" aria-hidden />
              ) : (
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  aria-hidden
                >
                  <path
                    d="M3.4 20.4 21 12 3.4 3.6 3 10.4 15 12 3 13.6l.4 6.8Z"
                    fill="currentColor"
                  />
                </svg>
              )}
            </button>
          </div>
        </div>
      </div>
      <p className="composer-hint">
        {conversionIntent
          ? "PDF→Excel runs locally (no OpenAI embeddings) · Attach PDF · Send to convert"
          : readyCount > 0
            ? `${readyCount} ready attachment${readyCount === 1 ? "" : "s"} · `
            : ""}
        {!conversionIntent
          ? "Paperclip to attach · Enter to send · Shift+Enter for a new line"
          : ""}
      </p>
    </form>
  );
}
