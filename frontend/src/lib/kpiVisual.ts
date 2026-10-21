import { deltaTone } from "./kpis";
import type { DeltaTone, Kpi } from "./kpis";

export type KpiCategory = "money" | "operations" | "quality" | "people" | "marketing" | "other";

export const CATEGORY_LABEL: Record<KpiCategory, string> = {
  money: "Money", operations: "Operations", quality: "Quality", people: "People", marketing: "Marketing", other: "Other",
};

/** Role groups (backend roles.py) folded into the six KPI categories. */
const GROUP_CATEGORY: Record<string, KpiCategory> = {
  money: "money", time: "operations", quantity: "operations", location: "operations", operations: "operations", health: "operations",
  flag: "quality", people: "people", marketing: "marketing", identity: "other", category: "other",
};

const ROLE_GROUPS: Record<string, string> = {};
const addRoles = (group: string, names: string) => names.split(" ").forEach((n) => (ROLE_GROUPS[n] = group));
addRoles("time", "pickup_date delivery_date ship_date hire_date admission_date discharge_date due_date delivery_time promised_time delay wait_time lead_time");
addRoles("money", "revenue price discount salary cost profit margin balance");
addRoles("quantity", "quantity weight stops emissions utilization");
addRoles("location", "distance latitude longitude city region country warehouse route");
addRoles("people", "age tenure rating satisfaction experience overtime performance_score gender job_role education department");
addRoles("operations", "inventory_level reorder_point safety_stock backorder_qty vehicle_type carrier weather traffic priority shift status transport_mode");
addRoles("marketing", "impressions clicks conversions leads channel campaign segment");
addRoles("health", "length_of_stay diagnosis");
addRoles("flag", "late_flag return_flag attrition_flag churn_flag readmitted_flag holiday_flag stockout_flag");
addRoles("identity", "order_id product_id account_id transaction_id supplier_id doctor_id vehicle_id");
// a defect rate is about quality, and the ids of people stand for people
const ROLE_CATEGORY: Record<string, KpiCategory> = {
  defect_rate: "quality", customer_id: "people", employee_id: "people", patient_id: "people", driver_id: "people",
};

/** Category by the first known role named in the KPI's formula; "other" when none is recognised. */
export function kpiCategory(kpi: Pick<Kpi, "formula">): KpiCategory {
  for (const token of kpi.formula.match(/[a-z_]+/g) ?? []) {
    if (ROLE_CATEGORY[token]) return ROLE_CATEGORY[token];
    const group = ROLE_GROUPS[token];
    if (group) return GROUP_CATEGORY[group] ?? "other";
  }
  return "other";
}

export type TrendColour = "success" | "danger" | "primary";

/** Trend colour by meaning: improving = success, worsening = danger, no change / no direction / no delta = primary. */
export function trendColour(kpi: Pick<Kpi, "direction" | "delta" | "skipped_last_period">): TrendColour {
  if (kpi.delta === undefined || kpi.skipped_last_period) return "primary";
  const tone: DeltaTone = deltaTone(kpi.direction, kpi.delta);
  return tone === "good" ? "success" : tone === "bad" ? "danger" : "primary";
}
