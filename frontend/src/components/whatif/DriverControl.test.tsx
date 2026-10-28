import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { clampToDriver } from "../../lib/whatif";
import type { CategoricalDriver, NumericDriver } from "../../lib/whatif";
import { DriverControl } from "./DriverControl";

const price: NumericDriver = { name: "unit_price", kind: "numeric", min: 10, max: 110, step: 5, p5: 20, p95: 60, baseline: 40 };
const discount: NumericDriver = { name: "revenue", kind: "percent", min: -50, max: 50, step: 5, large_change: 45, baseline: 0 };
const region: CategoricalDriver = { name: "region", kind: "categorical", categories: ["North", "South"], baseline: "South" };

describe("clampToDriver", () => {
  it("never leaves the observed range and snaps to the step", () => {
    expect(clampToDriver(price, 500)).toBe(110);
    expect(clampToDriver(price, -3)).toBe(10);
    expect(clampToDriver(price, 42)).toBe(40);
    expect(clampToDriver(price, 43)).toBe(45);
    expect(clampToDriver(price, Number.NaN)).toBe(40);
  });
});

describe("DriverControl", () => {
  it("is bounded by the driver's min, max and step", () => {
    render(<DriverControl driver={price} value={40} onChange={() => undefined} />);
    const slider = screen.getByRole("slider", { name: "unit_price" });
    expect(slider).toHaveAttribute("min", "10");
    expect(slider).toHaveAttribute("max", "110");
    expect(slider).toHaveAttribute("step", "5");
    expect(screen.getByText("10")).toBeInTheDocument();
    expect(screen.getByText("110")).toBeInTheDocument();
  });

  it("reports a value that stays inside the bounds", () => {
    const onChange = vi.fn();
    render(<DriverControl driver={price} value={40} onChange={onChange} />);
    fireEvent.change(screen.getByRole("slider"), { target: { value: "9999" } });
    expect(onChange).toHaveBeenLastCalledWith(110);
  });

  it("marks the typical range on the track and says when the value is outside it", () => {
    const { rerender } = render(<DriverControl driver={price} value={40} onChange={() => undefined} />);
    const band = screen.getByTestId("typical-unit_price");
    expect(band).toHaveStyle({ left: "10%", width: "40%" });
    expect(screen.getByText("Typical: 20 to 60")).toBeInTheDocument();
    rerender(<DriverControl driver={price} value={100} onChange={() => undefined} />);
    expect(screen.getByText("Outside the typical range")).toBeInTheDocument();
  });

  it("shows percent drivers with a sign", () => {
    render(<DriverControl driver={discount} value={10} onChange={() => undefined} />);
    expect(screen.getByTestId("value-revenue")).toHaveTextContent("+10%");
    expect(screen.getByText("-50%")).toBeInTheDocument();
  });

  it("makes no data-range claim for percent drivers, only flags a large change", () => {
    const { rerender } = render(<DriverControl driver={discount} value={10} onChange={() => undefined} />);
    expect(screen.queryByTestId("typical-revenue")).not.toBeInTheDocument();
    expect(screen.queryByText(/Typical/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Outside the typical range/)).not.toBeInTheDocument();
    expect(screen.queryByText("Large change")).not.toBeInTheDocument();
    rerender(<DriverControl driver={discount} value={50} onChange={() => undefined} />);
    expect(screen.getByText("Large change")).toBeInTheDocument();
    expect(screen.queryByText(/Outside the typical range/)).not.toBeInTheDocument();
  });

  it("offers only the known categories", () => {
    const onChange = vi.fn();
    render(<DriverControl driver={region} value="South" onChange={onChange} />);
    const select = screen.getByRole("combobox", { name: "region" });
    expect(Array.from((select as HTMLSelectElement).options).map((o) => o.value)).toEqual(["North", "South"]);
    fireEvent.change(select, { target: { value: "North" } });
    expect(onChange).toHaveBeenCalledWith("North");
  });
});
