import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, proxy API + websocket calls to a locally running bot.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://localhost:8080",
      "/ws": { target: "ws://localhost:8080", ws: true },
    },
  },
});
