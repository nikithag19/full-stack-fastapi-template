import path from "node:path"
import react from "@vitejs/plugin-react-swc"
import { defineConfig } from "vitest/config"

// Standalone Vitest config. We deliberately omit the TanStack Router plugin
// (it scans/generates the route tree and isn't needed for component tests) and
// reuse the project's SWC React plugin, which is compatible with the installed
// Vite 7.
export default defineConfig({
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  plugins: [react()],
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/unit/**/*.test.{ts,tsx}"],
  },
})
