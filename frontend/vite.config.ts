import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Default appType "spa" serves index.html for unknown paths (e.g. /pdf-xcel refresh).
  appType: "spa",
  server: {
    port: 5173,
  },
  preview: {
    port: 5173,
  },
});
