import path from "node:path"
import react from "@vitejs/plugin-react-swc"
import { defineConfig } from "vitest/config"

// Unit test config. Deliberately scoped to tests/api-keys/**/*.test.tsx so
// it never picks up the Playwright e2e specs (tests/*.spec.ts).
export default defineConfig({
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  plugins: [react()],
  test: {
    environment: "jsdom",
    include: ["tests/api-keys/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/api-keys/setup.ts"],
    // globals are required for @testing-library/react auto-cleanup
    globals: true,
  },
})
