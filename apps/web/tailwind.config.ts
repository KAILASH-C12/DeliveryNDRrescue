import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./features/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        subtle: "var(--bg-subtle)",
        line: "var(--border-line)",
        ink: {
          DEFAULT: "var(--text-primary)",
          secondary: "var(--text-secondary)",
          muted: "var(--text-muted)",
        },
        brand: {
          emerald: "#22C55E",
          emeraldDark: "#16A34A",
          lime: "#C4E137",
          amber: "#F4B731",
          rose: "#DF4D6C",
        },
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "ui-monospace", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(17, 19, 21, 0.04)",
        float: "0 10px 30px rgba(17, 19, 21, 0.08)",
      },
    },
  },
  plugins: [],
};

export default config;
