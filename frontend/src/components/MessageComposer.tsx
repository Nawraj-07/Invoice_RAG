import {
  ChangeEvent,
  FormEvent,
  KeyboardEvent,
  useEffect,
  useRef,
} from "react";

type Props = {
  value: string;
  loading: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onPreviewHits?: () => void;
  sticky?: boolean;
};

export function MessageComposer({
  value,
  loading,
  onChange,
  onSubmit,
  onPreviewHits,
  sticky = false,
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
        <textarea
          ref={ref}
          value={value}
          onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
            onChange(event.target.value)
          }
          onKeyDown={onKeyDown}
          placeholder="Ask anything about accounting, finance, audit..."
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
      <p className="composer-hint">
        Enter to send · Shift+Enter for a new line
      </p>
    </form>
  );
}
