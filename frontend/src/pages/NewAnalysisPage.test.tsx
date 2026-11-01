import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import NewAnalysisPage from "./NewAnalysisPage";

const renderPage = () =>
  render(
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <NewAnalysisPage />
    </MemoryRouter>,
  );

describe("NewAnalysisPage stepper", () => {
  it("marks the active step with aria-current and moves to Upload", () => {
    renderPage();
    const steps = screen.getByRole("list", { name: "Progress" });
    expect(steps.querySelector('[aria-current="step"]')).toHaveTextContent("Niches");
    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(steps.querySelector('[aria-current="step"]')).toHaveTextContent("Upload");
    expect(screen.getByRole("button", { name: /Change niches/ })).toBeInTheDocument();
  });
});
