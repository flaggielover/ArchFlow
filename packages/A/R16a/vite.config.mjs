import { defineConfig } from "vite";

export default defineConfig({
  preview: {
    host: "127.0.0.1", port: 4173, strictPort: true, cors: false,
    proxy: { "^/api/": { target: "http://127.0.0.1:8787", timeout: 4000 } }
  }
});
