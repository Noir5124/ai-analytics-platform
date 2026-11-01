import { BarChart3, Boxes, Briefcase, Check, HeartPulse, Megaphone, Shapes, ShoppingBag, Truck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState } from "react";
import { NICHES } from "../lib/datasets";
import { Badge } from "./ui/Badge";

const ICONS: Record<string, LucideIcon> = {
  sales_retail: ShoppingBag,
  delivery_logistics: Truck,
  hr_employee: Briefcase,
  finance: BarChart3,
  marketing: Megaphone,
  healthcare_ops: HeartPulse,
  supply_chain: Boxes,
  other: Shapes,
};

export const MAX_NICHES = 3;
const OTHER = "other";

interface NicheCardsProps {
  value: string[];
  onChange: (next: string[]) => void;
}

export function NicheCards({ value, onChange }: NicheCardsProps) {
  const [limitHit, setLimitHit] = useState(false);

  const toggle = (id: string) => {
    if (value.includes(id)) {
      setLimitHit(false);
      onChange(value.filter((v) => v !== id)); // removing the primary promotes the next one
    } else if (id === OTHER) {
      setLimitHit(false);
      onChange([OTHER]); // Other is used on its own
    } else if (value.filter((v) => v !== OTHER).length >= MAX_NICHES) {
      setLimitHit(true);
    } else {
      setLimitHit(false);
      onChange([...value.filter((v) => v !== OTHER), id]);
    }
  };

  return (
    <div className="space-y-3">
      <div role="group" aria-label="Dataset niches" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {NICHES.map((n) => {
          const Icon = ICONS[n.id];
          const selected = value.includes(n.id);
          const primary = value[0] === n.id;
          return (
            <button
              key={n.id}
              type="button"
              role="checkbox"
              aria-checked={selected}
              onClick={() => toggle(n.id)}
              className={`relative flex items-start gap-3 rounded-xl border bg-surface p-4 text-left shadow-card transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                selected ? "border-primary bg-primary-soft ring-1 ring-primary" : "border-line hover:border-line-strong"
              }`}
            >
              <span className="rounded-lg bg-primary-soft p-2 text-primary">
                <Icon className="h-5 w-5" aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold text-ink">{n.label}</span>
                <span className="block text-xs text-ink-2">{n.description}</span>
              </span>
              {selected && (
                <span className="flex flex-col items-end gap-1">
                  <Check className="h-4 w-4 text-primary" aria-hidden="true" />
                  {primary && <Badge tone="primary">Primary</Badge>}
                </span>
              )}
            </button>
          );
        })}
      </div>
      <p className={`text-xs ${limitHit ? "text-danger" : "text-ink-2"}`} aria-live="polite">
        {limitHit ? "Pick up to 3 niches" : "Pick 1–3 niches. The first one you choose is the primary niche. Other is used on its own."}
      </p>
    </div>
  );
}
