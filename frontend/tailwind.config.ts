import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        porcelain: "#eef3f1",
        ink: "#1a2b28",
        pine: "#0f5c56",
        pineDark: "#0b433f",
        clay: "#c45c26",
        mist: "#d5e0dc",
        paper: "#f7faf8",
      },
      fontFamily: {
        sans: ['"Nunito Sans"', "Segoe UI", "Candara", "sans-serif"],
      },
      boxShadow: {
        panel: "0 10px 30px -18px rgba(26, 43, 40, 0.45)",
      },
    },
  },
  plugins: [],
};

export default config;
