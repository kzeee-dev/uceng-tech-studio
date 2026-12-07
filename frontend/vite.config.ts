import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const apiProxy = { "/api": "http://127.0.0.1:8765" };

export default defineConfig({
  plugins: [react()],
  server: { host: "0.0.0.0", port: 5173, proxy: apiProxy },
  preview: { host: "0.0.0.0", port: 5173, strictPort: true, proxy: apiProxy },
});
