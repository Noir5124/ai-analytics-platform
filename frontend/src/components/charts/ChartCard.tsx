import { Download, MoreHorizontal } from "lucide-react";
import { useRef, useState } from "react";
import type { ReactNode } from "react";
import type { ChartSpec } from "../../lib/charts";
import { insightFor } from "../../lib/insights";
import { Badge } from "../ui/Badge";
import { Card } from "../ui/Card";
import type { CardAccent } from "../ui/Card";
import { Menu } from "../ui/Menu";
import { downloadCsv, downloadPng } from "./exportChart";
import { useChartTheme } from "./shared";

const ACCENTS = ["money", "operations", "quality", "people", "marketing", "other"];

const UNIT_LABEL: Record<string, string> = {
  currency: "Currency", percent: "Percent", count: "Count", hours: "Hours", days: "Days", km: "km", kg: "kg", score: "Score", ratio: "Ratio",
};

export function ChartCard({ spec, children }: { spec: ChartSpec; children: ReactNode }) {
  const [failed, setFailed] = useState(false);
  const body = useRef<HTMLDivElement>(null);
  useChartTheme();

  const png = async () => {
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
  const accent: CardAccent = ACCENTS.includes(spec.accent ?? "") ? (spec.accent as CardAccent) : "primary";
  const canPng = spec.type !== "lollipop"; // drawn in HTML, not SVG
  const items = [
    ...(canPng ? [{ id: "png", label: "Download PNG", icon: Download, onSelect: png }] : []),
    { id: "csv", label: "Download CSV", icon: Download, onSelect: () => downloadCsv(spec) },
  ];
  return (
    <Card role="region" aria-label={spec.title} accent={accent} padding="md" className="min-w-0">
      <header className="mb-3 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="truncate text-base font-semibold text-ink" title={spec.title}>{spec.title}</h3>
          {spec.subtitle && <p className="mt-0.5 text-xs text-ink-2">{spec.subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {unit && <Badge tone="primary">{unit}</Badge>}
          <Menu label={`Options for ${spec.title}`} trigger={<MoreHorizontal className="m-1.5 h-4 w-4" aria-hidden="true" />} items={items} />
        </div>
      </header>
      {insight && (
        <p data-testid="chart-insight" className="mb-3 flex items-start gap-2 text-sm font-medium text-ink">
          <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary" />
          {insight}
        </p>
      )}
      <div ref={body} className="solid-inset rounded-lg p-3">{children}</div>
      {failed && <p role="status" className="mt-2 text-xs text-danger">Couldn&apos;t export this chart as an image. Try the CSV instead.</p>}
    </Card>
  );
}
