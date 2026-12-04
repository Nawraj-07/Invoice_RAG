/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string;
  /** Sidebar KB upload rail; omit or false to hide (default). */
  readonly VITE_ENABLE_KB_SIDEBAR?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
