type Props = {
  status: string;
  compact?: boolean;
};

const LABELS: Record<string, string> = {
  uploaded: "Uploaded",
  pending: "Pending",
  validating: "Validating",
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
  expired: "Expired",
  deleted: "Deleted",
  selected: "Selected",
  uploading: "Uploading",
  rejected: "Rejected",
};

export function DocumentStatusBadge({ status, compact = false }: Props) {
  const key = (status || "unknown").toLowerCase();
  const label = LABELS[key] || status;
  return (
    <span
      className={[
        "doc-status-badge",
        `doc-status-badge--${key}`,
        compact ? "doc-status-badge--compact" : "",
      ]
        .filter(Boolean)
        .join(" ")}
      title={label}
    >
      {label}
    </span>
  );
}
