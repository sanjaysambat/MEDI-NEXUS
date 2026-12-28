import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#120826",
          900: "#17132B",
          800: "#261A47",
          700: "#3B286B",
        },
        brand: {
          50: "#F7F3FF",
          100: "#EDE2FF",
          200: "#DEC8FF",
          300: "#C8A2FF",
          400: "#AE6BFF",
          500: "#9400FF",
          600: "#7000D8",
          700: "#5B0BA3",
          800: "#4B0082",
          900: "#2E0659",
        },
        medical: {
          50: "#F7F3FF",
          100: "#EDE2FF",
          200: "#DEC8FF",
          300: "#C8A2FF",
          400: "#AE6BFF",
          500: "#9400FF",
          600: "#7000D8",
          700: "#5B0BA3",
          800: "#4B0082",
          900: "#2E0659",
        },
        cyan: { electric: "#9400FF" },
        teal: { brand: "#7000D8" },
        mist: {
          DEFAULT: "#F8F5FF",
          50: "#FBF9FF",
          100: "#F4EEFF",
          200: "#E8DCFF",
          300: "#D8C4FF",
          400: "#9D8BC2",
          600: "#5F5282",
          700: "#3D315E",
        },
        danger: {
          DEFAULT: "#DC2626",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-sans)", "system-ui", "sans-serif"],
      },
      boxShadow: {
        xs: "0 1px 2px 0 rgba(75, 0, 130, 0.05)",
        card: "0 8px 28px -4px rgba(112, 0, 216, 0.07), 0 2px 6px -1px rgba(75, 0, 130, 0.04)",
        lift: "0 14px 36px -6px rgba(112, 0, 216, 0.14)",
      },
      borderRadius: {
        card: "1rem",
        control: "0.625rem",
      },
      transitionDuration: {
        base: "200ms",
        fast: "120ms",
      },
    },
  },
  plugins: [],
};

export default config;
