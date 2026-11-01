import type { Config } from "tailwindcss";

// Every colour is a CSS variable holding RGB channels (see src/index.css), so one set of semantic names
// serves both themes. This file and index.css are the only places raw colour values live.
const token = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;

export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: token("canvas"),
        surface: { DEFAULT: token("surface"), 2: token("surface-2"), 3: token("surface-3") },
        line: { DEFAULT: token("line"), strong: token("line-strong") },
        ink: { DEFAULT: token("ink"), 2: token("ink-2"), 3: token("ink-3") },
        primary: {
          DEFAULT: token("primary"),
          hover: token("primary-hover"),
          soft: token("primary-soft"),
        },
        "on-primary": token("on-primary"),
        success: { DEFAULT: token("success"), soft: token("success-soft") },
        warning: { DEFAULT: token("warning"), soft: token("warning-soft") },
        danger: { DEFAULT: token("danger"), soft: token("danger-soft") },
        // KPI category accents: identity is never colour-only (every category also has an icon and a name).
        cat: {
          money: token("cat-money"),
          operations: token("cat-operations"),
          quality: token("cat-quality"),
          people: token("cat-people"),
          marketing: token("cat-marketing"),
          other: token("cat-other"),
        },
      },
      boxShadow: {
        card: "var(--card-shadow)",
        pop: "var(--pop-shadow)",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
