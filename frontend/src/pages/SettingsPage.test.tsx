import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ui/Toast";
import { ThemeProvider } from "../theme/ThemeProvider";
import SettingsPage from "./SettingsPage";

vi.mock("../auth/AuthProvider", () => ({ useAuth: () => ({ logout: vi.fn() }) }));

beforeEach(() => {
  localStorage.clear();
  window.matchMedia = ((q: string) => ({
    matches: false,
    media: q,
    addEventListener() {},
    removeEventListener() {},
    addListener() {},
    removeListener() {},
  })) as never;
});

const renderPage = () =>
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <ThemeProvider>
        <ToastProvider>
          <SettingsPage />
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>,
  );

describe("SettingsPage", () => {
  it("sets and persists the theme from the Appearance control", () => {
    renderPage();
    expect(screen.getByRole("radiogroup", { name: "Theme" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Dark" }));
    expect(screen.getByRole("radio", { name: "Dark" })).toBeChecked();
    expect(localStorage.getItem("fyp-theme")).toBe("dark");
  });

  it("puts the danger zone after the privacy card", () => {
    renderPage();
    const privacy = screen.getByRole("heading", { name: "How we handle your data" });
    const danger = screen.getByRole("heading", { name: "Danger zone" });
    expect(privacy.compareDocumentPosition(danger) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByRole("button", { name: "Delete account" })).toBeInTheDocument();
  });
});
