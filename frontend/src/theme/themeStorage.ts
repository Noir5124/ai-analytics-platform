export type ThemeChoice = "system" | "light" | "dark";

export const THEME_KEY = "fyp-theme";

export function readStoredTheme(): ThemeChoice {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

export function writeStoredTheme(choice: ThemeChoice): void {
  try {
    localStorage.setItem(THEME_KEY, choice);
  } catch {
    // storage unavailable; the choice still applies for this session
  }
}
