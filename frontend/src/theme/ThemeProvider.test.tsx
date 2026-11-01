import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeProvider, useTheme } from "./ThemeProvider";
import { readStoredTheme, writeStoredTheme } from "./themeStorage";

type Listener = (e: { matches: boolean }) => void;

function mockMatchMedia(initialDark: boolean) {
  let dark = initialDark;
  const listeners = new Set<Listener>();
  window.matchMedia = vi.fn().mockImplementation(() => ({
    get matches() {
      return dark;
    },
    media: "(prefers-color-scheme: dark)",
    addEventListener: (_: string, l: Listener) => listeners.add(l),
    removeEventListener: (_: string, l: Listener) => listeners.delete(l),
    addListener: (l: Listener) => listeners.add(l),
    removeListener: (l: Listener) => listeners.delete(l),
  })) as unknown as typeof window.matchMedia;
  return {
    set(v: boolean) {
      dark = v;
      listeners.forEach((l) => l({ matches: v }));
    },
  };
}

function Probe() {
  const { choice, resolved, toggle } = useTheme();
  return (
    <button onClick={toggle}>
      {choice}/{resolved}
    </button>
  );
}

beforeEach(() => {
  localStorage.clear();
  document.documentElement.className = "";
  document.documentElement.removeAttribute("data-theme");
});
afterEach(() => vi.restoreAllMocks());

describe("themeStorage", () => {
  it("reads system for empty, junk and throwing storage", () => {
    expect(readStoredTheme()).toBe("system");
    localStorage.setItem("fyp-theme", "purple");
    expect(readStoredTheme()).toBe("system");
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readStoredTheme()).toBe("system");
  });
  it("reads a valid stored value", () => {
    localStorage.setItem("fyp-theme", "dark");
    expect(readStoredTheme()).toBe("dark");
  });
  it("does not throw when setItem throws", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => writeStoredTheme("dark")).not.toThrow();
  });
});

describe("ThemeProvider", () => {
  it("toggle from a light-resolved system page stores dark and marks the root", () => {
    mockMatchMedia(false);
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("button")).toHaveTextContent("system/light");
    act(() => screen.getByRole("button").click());
    expect(localStorage.getItem("fyp-theme")).toBe("dark");
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");
    expect(screen.getByRole("button")).toHaveTextContent("dark/dark");
  });
  it("follows an OS change while the choice is system", () => {
    const mq = mockMatchMedia(false);
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    );
    expect(screen.getByRole("button")).toHaveTextContent("system/light");
    act(() => mq.set(true));
    expect(screen.getByRole("button")).toHaveTextContent("system/dark");
    expect(document.documentElement).toHaveClass("dark");
  });
  it("ignores OS changes once the user chose explicitly", () => {
    const mq = mockMatchMedia(false);
    localStorage.setItem("fyp-theme", "light");
    render(
      <ThemeProvider>
        <Probe />
      </ThemeProvider>,
    );
    act(() => mq.set(true));
    expect(screen.getByRole("button")).toHaveTextContent("light/light");
    expect(document.documentElement).not.toHaveClass("dark");
  });
});
