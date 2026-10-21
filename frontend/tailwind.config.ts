import type { Config } from "tailwindcss";

// Theme tokens ("Frosted aura"). This is the only place raw hex values live.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        primary: {
          50: "#F2F5F6",
          100: "#E2E8EB",
          200: "#C4D1D7",
          300: "#A4B7C0",
          400: "#809AA8",
          500: "#5C7E8F",
          600: "#4B6775",
          700: "#3B515C",
          800: "#2A3A42",
          900: "#1A2328",
          DEFAULT: "#5C7E8F",
        },
        muted: {
          DEFAULT: "#A2A2A2",
          100: "#EEEEEE",
          200: "#DEDEDE",
          300: "#CBCBCB",
          400: "#B6B6B6",
          500: "#A2A2A2",
          600: "#858585",
          700: "#686868",
        },
        frost: {
          DEFAULT: "#D4DDE2",
          light: "#EAEEF1",
          dark: "#BBC2C7",
        },
        white: "#FFFFFF",
        success: "#5E8C6A",
        warning: "#B8925A",
        danger: "#A65E5E",
        // KPI category accents: a harmonised, desaturated categorical set (validated with the dataviz checks;
        // identity is never colour-only because every category also has an icon and a name).
        cat: {
          money: "#5C7E8F",
          operations: "#1F8F86",
          quality: "#8A72BA",
          people: "#B85C80",
          marketing: "#C08A2E",
          other: "#7F9338",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
