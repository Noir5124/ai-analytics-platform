import { useId } from "react";
import { clampToDriver, formatDriverValue, hasTypicalRange, isLargeChange, isOutsideTypical, typicalRange } from "../../lib/whatif";
import type { Driver, InputValue } from "../../lib/whatif";

interface Props {
  driver: Driver;
  value: InputValue;
  onChange: (value: InputValue) => void;
}

/** One input of the simulator. A slider can never leave [min, max], the range the data covers; the band on its track
 *  marks the typical range (where 90% of the data lies) when the driver has one; percent drivers only flag big changes. */
export function DriverControl({ driver, value, onChange }: Props) {
  const id = useId();
  const labelId = `${id}-label`;

  if (driver.kind === "categorical") {
    return (
      <div className="space-y-1.5">
        <label id={labelId} htmlFor={id} className="block text-sm font-medium text-ink">
          {driver.name}
        </label>
        <select
          id={id}
          value={String(value)}
          onChange={(e) => onChange(e.target.value)}
          className="block w-full rounded-lg border border-line-strong bg-surface-2 px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
        >
          {driver.categories.map((c) => (
            <option key={c} value={c}>
              {c}
              {c === driver.baseline ? " (usual)" : ""}
            </option>
          ))}
        </select>
      </div>
    );
  }

  const n = Number(value);
  const band = typicalRange(driver);
  const typical = hasTypicalRange(driver);
  const outside = isOutsideTypical(driver, n);
  const large = isLargeChange(driver, n);
  const changed = n !== driver.baseline;
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <label id={labelId} htmlFor={id} className="text-sm font-medium text-ink">
          {driver.name}
        </label>
        <span data-testid={`value-${driver.name}`} className={`text-sm font-semibold tabular-nums ${changed ? "text-primary" : "text-ink-2"}`}>
          {formatDriverValue(driver, n)}
        </span>
      </div>
      <div className="relative flex h-6 items-center">
        <div className="pointer-events-none absolute inset-x-0 h-2 rounded-full bg-surface-3" aria-hidden="true">
          {typical && (
            <div
              data-testid={`typical-${driver.name}`}
              className="absolute inset-y-0 rounded-full bg-primary/30"
              style={{ left: `${band.left}%`, width: `${band.width}%` }}
            />
          )}
        </div>
        <input
          id={id}
          type="range"
          min={driver.min}
          max={driver.max}
          step={driver.step}
          value={n}
          aria-valuetext={formatDriverValue(driver, n)}
          onChange={(e) => onChange(clampToDriver(driver, Number(e.target.value)))}
          className="relative w-full cursor-pointer appearance-none bg-transparent focus-visible:outline-none [&::-moz-range-track]:bg-transparent [&::-webkit-slider-runnable-track]:bg-transparent [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:h-4 [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-surface [&::-webkit-slider-thumb]:bg-primary [&::-webkit-slider-thumb]:shadow-card [&::-moz-range-thumb]:h-4 [&::-moz-range-thumb]:w-4 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-2 [&::-moz-range-thumb]:border-surface [&::-moz-range-thumb]:bg-primary [&::-moz-range-thumb]:shadow focus-visible:[&::-webkit-slider-thumb]:ring-2 focus-visible:[&::-webkit-slider-thumb]:ring-primary focus-visible:[&::-webkit-slider-thumb]:ring-offset-2 focus-visible:[&::-webkit-slider-thumb]:ring-offset-canvas focus-visible:[&::-moz-range-thumb]:outline focus-visible:[&::-moz-range-thumb]:outline-2 focus-visible:[&::-moz-range-thumb]:outline-primary"
        />
      </div>
      <div className="flex justify-between text-xs text-ink-2">
        <span>{formatDriverValue(driver, driver.min)}</span>
        {typical ? (
          <span className={outside ? "font-medium text-warning" : ""}>
            {outside ? "Outside the typical range" : `Typical: ${formatDriverValue(driver, driver.p5 as number)} to ${formatDriverValue(driver, driver.p95 as number)}`}
          </span>
        ) : (
          <span className={large ? "font-medium text-warning" : ""}>{large ? "Large change" : ""}</span>
        )}
        <span>{formatDriverValue(driver, driver.max)}</span>
      </div>
    </div>
  );
}
