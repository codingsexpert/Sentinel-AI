import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "rgb(var(--c-canvas) / <alpha-value>)",
        surface: "rgb(var(--c-surface) / <alpha-value>)",
        surfaceAlt: "rgb(var(--c-surface-alt) / <alpha-value>)",
        border: "rgb(var(--c-border) / <alpha-value>)",
        ink: "rgb(var(--c-ink) / <alpha-value>)",
        inkMuted: "rgb(var(--c-ink-muted) / <alpha-value>)",
        accent: "rgb(var(--c-accent) / <alpha-value>)",
        severity: {
          low: "rgb(var(--c-sev-low) / <alpha-value>)",
          medium: "rgb(var(--c-sev-medium) / <alpha-value>)",
          high: "rgb(var(--c-sev-high) / <alpha-value>)",
          critical: "rgb(var(--c-sev-critical) / <alpha-value>)",
        },
        ok: "rgb(var(--c-ok) / <alpha-value>)",
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
