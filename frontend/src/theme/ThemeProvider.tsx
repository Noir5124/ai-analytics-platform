import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { readStoredTheme, writeStoredTheme, type ThemeChoice } from "./themeStorage";

export type { ThemeChoice };

interface ThemeValue {
  choice: ThemeChoice;
  resolved: "light" | "dark";
  setChoice(c: ThemeChoice): void;
  toggle(): void;
}

const QUERY = "(prefers-color-scheme: dark)";

function osPrefersDark(): boolean {
  try {
    return typeof window !== "undefined" && !!window.matchMedia?.(QUERY).matches;
  } catch {
    return false;
  }
}

function applyTheme(resolved: "light" | "dark") {
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.setAttribute("data-theme", resolved);
  root.style.colorScheme = resolved;
}

const ThemeContext = createContext<ThemeValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [choice, setChoiceState] = useState<ThemeChoice>(readStoredTheme);
  const [osDark, setOsDark] = useState<boolean>(osPrefersDark);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia(QUERY);
    const onChange = (e: { matches: boolean }) => setOsDark(e.matches);
    setOsDark(mq.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  const resolved: "light" | "dark" = choice === "system" ? (osDark ? "dark" : "light") : choice;

  useEffect(() => applyTheme(resolved), [resolved]);

  const setChoice = useCallback((c: ThemeChoice) => {
    writeStoredTheme(c);
    setChoiceState(c);
  }, []);

  const toggle = useCallback(() => setChoice(resolved === "dark" ? "light" : "dark"), [resolved, setChoice]);

  const value = useMemo(() => ({ choice, resolved, setChoice, toggle }), [choice, resolved, setChoice, toggle]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
