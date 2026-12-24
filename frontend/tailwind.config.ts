import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#0B0D10",
        surface: "#12161B",
        surfaceAlt: "#181D24",
        border: "#252C36",
        ink: "#EEF1F5",
        inkMuted: "#98A2B3",
        accent: "#3B82F6",
        severity: {
          low: "#38BDF8",
          medium: "#F59E0B",
          high: "#F97316",
          critical: "#EF4444",
        },
        ok: "#22C55E",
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
