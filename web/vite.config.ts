import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: {
    // Fonts and pictures stay files of their own: the security rules of the page expect that.
    assetsInlineLimit: 0,
    rollupOptions: {
      input: { admin: fileURLToPath(new URL("admin/index.html", import.meta.url)) },
    },
  },
});
