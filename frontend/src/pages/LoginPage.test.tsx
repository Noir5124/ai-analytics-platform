import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../lib/api";
import LoginPage from "./LoginPage";

const login = vi.fn();
vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ user: null, status: "anonymous", login, register: vi.fn(), logout: vi.fn() }),
}));

function renderPage() {
  render(
    <MemoryRouter initialEntries={["/login"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <LoginPage />
    </MemoryRouter>,
  );
}

async function submit() {
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.co" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "whatever-pass1" } });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  });
}

describe("LoginPage", () => {
  beforeEach(() => {
    login.mockReset();
  });

  it("shows friendly copy for invalid credentials", async () => {
    login.mockImplementation(async () => {
      throw new ApiError(401, "invalid_credentials", "bad");
    });
    renderPage();
    await submit();
    expect(await screen.findByText("Email or password is incorrect.")).toBeInTheDocument();
  });

  it("shows rate-limit copy", async () => {
    login.mockImplementation(async () => {
      throw new ApiError(429, "rate_limited", "slow");
    });
    renderPage();
    await submit();
    expect(await screen.findByText("Too many attempts. Please wait a minute.")).toBeInTheDocument();
  });
});
