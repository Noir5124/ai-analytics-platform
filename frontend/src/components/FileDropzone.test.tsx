import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FileDropzone } from "./FileDropzone";

function drop(file: File) {
  fireEvent.drop(screen.getByTestId("dropzone"), { dataTransfer: { files: [file] } });
}

describe("FileDropzone", () => {
  it("rejects unsupported extensions", () => {
    const onFile = vi.fn();
    render(<FileDropzone onFile={onFile} />);
    drop(new File(["x"], "a.exe"));
    expect(screen.getByText("Only CSV and Excel files are supported")).toBeInTheDocument();
    expect(onFile).not.toHaveBeenCalled();
  });

  it("rejects files over 50 MB", () => {
    const onFile = vi.fn();
    render(<FileDropzone onFile={onFile} />);
    const big = new File(["x"], "big.csv");
    Object.defineProperty(big, "size", { value: 60 * 1024 * 1024 });
    drop(big);
    expect(screen.getByText("File exceeds 50 MB")).toBeInTheDocument();
    expect(onFile).not.toHaveBeenCalled();
  });

  it("accepts a valid csv", () => {
    const onFile = vi.fn();
    render(<FileDropzone onFile={onFile} />);
    const f = new File(["a,b"], "ok.csv");
    drop(f);
    expect(onFile).toHaveBeenCalledWith(f);
  });
});
