import { ChangeEvent, useRef } from "react";
import { PICKER_ACCEPT } from "../uploadConfig";

type Props = {
  disabled?: boolean;
  onFiles: (files: File[]) => void;
  title?: string;
};

export function AttachmentButton({
  disabled,
  onFiles,
  title = "Attach documents or images",
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);

  function onChange(event: ChangeEvent<HTMLInputElement>) {
    const list = event.target.files;
    if (!list?.length) return;
    onFiles(Array.from(list));
    event.target.value = "";
  }

  return (
    <>
      <button
        type="button"
        className="attach-btn"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        title={title}
        aria-label={title}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden>
          <path
            d="M16.5 6.5v9.2a4.5 4.5 0 0 1-9 0V7a3 3 0 0 1 6 0v8.2a1.5 1.5 0 0 1-3 0V8"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
      <input
        ref={inputRef}
        type="file"
        multiple
        hidden
        accept={PICKER_ACCEPT}
        disabled={disabled}
        onChange={onChange}
      />
    </>
  );
}
