/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  resolve:
    // Viewer evidence photographs the real 2D plan, so it keeps the real Konva renderer.
    mode === "e2e" && !process.env.RF05_INPUT
      ? {
          alias: {
            "react-konva": fileURLToPath(new URL("./e2e/shims/react-konva.tsx", import.meta.url)),
          },
        }
      : undefined,
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "vendor-react": ["react", "react-dom", "react-router-dom"],
          "vendor-konva": ["konva", "react-konva"],
          "vendor-query": ["@tanstack/react-query"],
          "vendor-ui": ["lucide-react", "@radix-ui/react-tooltip"],
          "vendor-state": ["zustand"],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
    coverage: {
      exclude: [
        "coverage/**",
        "dist/**",
        "e2e/**",
        "eslint.config.js",
        "node_modules/**",
        "playwright.config.ts",
        "vite.config.ts",
      ],
    },
    include: ["src/**/*.{test,spec}.{ts,tsx}", "tests/**/*.{test,spec}.{ts,tsx}"],
  },
}));
