import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PasswordStrength, scorePassword } from "./PasswordStrength";

describe("scorePassword", () => {
  it("scores short or single-class passwords as 0", () => {
    expect(scorePassword("short")).toBe(0);
    expect(scorePassword("aaaaaaaaaaaa")).toBe(0);
  });
  it("scores two classes at the minimum length as 1", () => {
    expect(scorePassword("longpassword1")).toBe(1);
  });
  it("caps at 4 for long, varied passwords", () => {
    expect(scorePassword("Longpassword1!xyz")).toBe(4);
  });
});

describe("PasswordStrength", () => {
  it("shows the label for the score", () => {
    render(<PasswordStrength password="Longpassword1!xyz" />);
    expect(screen.getByText("Strong")).toBeInTheDocument();
  });
});
