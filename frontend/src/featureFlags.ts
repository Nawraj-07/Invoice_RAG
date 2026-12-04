/**
 * Frontend feature flags (Vite bake-time).
 *
 * Values come from VITE_* env at build time. Unset / empty / anything other
 * than a clear truthy string means the feature is off.
 */
function isTruthyFlag(raw: string | undefined): boolean {
  const v = raw?.trim().toLowerCase();
  return v === "1" || v === "true" || v === "yes" || v === "on";
}

/** Sidebar Knowledge Base (PDF/TXT) upload rail — default hidden. */
export const ENABLE_KB_SIDEBAR = isTruthyFlag(
  import.meta.env.VITE_ENABLE_KB_SIDEBAR,
);
