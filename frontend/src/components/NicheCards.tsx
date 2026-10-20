import { BarChart3, Briefcase, HeartPulse, Megaphone, Shapes, ShoppingBag, Truck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { NICHES } from "../lib/datasets";

const ICONS: Record<string, LucideIcon> = {
  sales_retail: ShoppingBag,
  delivery_logistics: Truck,
  hr_employee: Briefcase,
  finance: BarChart3,
  marketing: Megaphone,
  healthcare_ops: HeartPulse,
  other: Shapes,
};

interface NicheCardsProps {
  value: string | null;
  onChange: (id: string) => void;
}

export function NicheCards({ value, onChange }: NicheCardsProps) {
  return (
    <div role="radiogroup" aria-label="Dataset niche" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {NICHES.map((n) => {
        const Icon = ICONS[n.id];
        const selected = value === n.id;
        return (
          <button
            key={n.id}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(n.id)}
            className={`flex items-start gap-3 rounded-xl border bg-white p-4 text-left transition-colors hover:bg-frost-light focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300 ${
              selected ? "border-primary ring-2 ring-primary-500" : "border-frost"
            }`}
          >
            <span className="rounded-lg bg-frost-light p-2 text-primary-600">
              <Icon className="h-5 w-5" aria-hidden="true" />
            </span>
            <span>
              <span className="block text-sm font-semibold text-primary-900">{n.label}</span>
              <span className="block text-xs text-muted-700">{n.description}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
