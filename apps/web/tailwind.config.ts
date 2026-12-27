import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./features/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: {
          DEFAULT: "#080B16",
          secondary: "#101629",
          elevated: "#141C33",
        },
        accent: {
          DEFAULT: "#8175FF",
          secondary: "#40B9D9",
        },
        status: {
          success: "#26C995",
          warning: "#F4B860",
          danger: "#F16D7A",
        },
        text: {
          primary: "#F4F5FC",
          secondary: "#929BB2",
          muted: "#646E87",
        },
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "ui-monospace", "monospace"],
      },
      boxShadow: {
        glass: "0 8px 32px rgba(4, 6, 15, 0.45)",
      },
    },
  },
  plugins: [],
};

export default config;
