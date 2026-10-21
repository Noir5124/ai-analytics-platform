import { Download, MoreHorizontal } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { ChartSpec } from "../../lib/charts";
import { insightFor } from "../../lib/insights";
import { downloadCsv, downloadPng } from "./exportChart";

const UNIT_LABEL: Record<string, string> = {
  currency: "Currency", percent: "Percent", count: "Count", hours: "Hours", days: "Days", km: "km", kg: "kg", score: "Score", ratio: "Ratio",
};

export function ChartCard({ spec, children }: { spec: ChartSpec; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const body = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const png = async () => {
    setOpen(false);
    const svg = body.current?.querySelector<SVGSVGElement>("svg.recharts-surface, svg[role='img']");
    if (!svg) return setFailed(true);
    try {
      setFailed(false);
      await downloadPng(svg, spec);
    } catch {
      setFailed(true);
    }
  };

  const unit = spec.unit ? UNIT_LABEL[spec.unit] : undefined;
  const insight = spec.insight ?? insightFor(spec);
  const canPng = spec.type !== "lollipop"; // drawn in HTML, not SVG
  return (
    <section ref={root} aria-label={spec.title} className="min-w-0 rounded-xl border border-frost bg-white p-5 shadow-sm">
      <header className="mb-3 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold text-primary-900" title={spec.title}>{spec.title}</h3>
          {spec.subtitle && <p className="mt-0.5 text-xs text-muted-700">{spec.subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {unit && <span className="rounded-full bg-frost-light px-2 py-0.5 text-xs font-medium text-primary-700">{unit}</span>}
          <div className="relative">
            <button
              type="button"
              aria-label={`Options for ${spec.title}`}
              aria-haspopup="menu"
              aria-expanded={open}
              onClick={() => setOpen((o) => !o)}
              className="rounded-lg p-1.5 text-muted-700 hover:bg-frost-light hover:text-primary-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
            >
              <MoreHorizontal className="h-4 w-4" aria-hidden="true" />
            </button>
            {open && (
              <div role="menu" className="absolute right-0 z-20 mt-1 w-44 rounded-xl border border-frost bg-white py-1 text-sm shadow-lg">
                {canPng && <button role="menuitem" type="button" onClick={png} className="flex w-full items-center gap-2 px-3 py-2 text-left text-primary-900 hover:bg-frost-light">
                  <Download className="h-4 w-4 text-muted-700" aria-hidden="true" /> Download PNG
                </button>}
                <button role="menuitem" type="button" onClick={() => { setOpen(false); downloadCsv(spec); }} className="flex w-full items-center gap-2 px-3 py-2 text-left text-primary-900 hover:bg-frost-light">
                  <Download className="h-4 w-4 text-muted-700" aria-hidden="true" /> Download CSV
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
      {insight && (
        <p data-testid="chart-insight" className="mb-3 flex items-start gap-2 text-sm font-medium text-primary-800">
          <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" />
          {insight}
        </p>
      )}
      <div ref={body}>{children}</div>
      {failed && <p role="status" className="mt-2 text-xs text-danger">Couldn&apos;t export this chart as an image. Try the CSV instead.</p>}
    </section>
  );
}
