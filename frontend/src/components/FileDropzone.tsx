import { DragEvent, ReactNode, useCallback, useState } from "react";

type Props = {
  disabled?: boolean;
  onDropFiles: (files: File[]) => void;
  children: ReactNode;
  className?: string;
};

export function FileDropzone({
  disabled,
  onDropFiles,
  children,
  className = "",
}: Props) {
  const [active, setActive] = useState(false);

  const onDragOver = useCallback(
    (event: DragEvent) => {
      if (disabled) return;
      event.preventDefault();
      event.stopPropagation();
      if (!active) setActive(true);
    },
    [active, disabled],
  );

  const onDragLeave = useCallback((event: DragEvent) => {
    event.preventDefault();
    event.stopPropagation();
    const related = event.relatedTarget as Node | null;
    if (related && event.currentTarget.contains(related)) return;
    setActive(false);
  }, []);

  const onDrop = useCallback(
    (event: DragEvent) => {
      if (disabled) return;
      event.preventDefault();
      event.stopPropagation();
      setActive(false);
      const files = Array.from(event.dataTransfer.files || []);
      if (files.length) onDropFiles(files);
    },
    [disabled, onDropFiles],
  );

  return (
    <div
      className={[
        "file-dropzone",
        active ? "file-dropzone--active" : "",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      onDragEnter={onDragOver}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
    >
      {children}
      {active ? (
        <div className="file-dropzone-overlay" aria-live="polite">
          <div className="file-dropzone-card">
            <strong>Drop documents to upload</strong>
            <p>PDF, DOCX, XLSX, CSV and other supported types</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
