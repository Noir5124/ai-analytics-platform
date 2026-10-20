// Mirrors backend/app/niches/roles.py (ids, expected type, multi, group). Keep in sync.
export interface RoleOption {
  id: string;
  label: string;
  type: string;
  multi: boolean;
}

export interface RoleGroup {
  group: string;
  label: string;
  roles: RoleOption[];
}

export const ROLE_GROUPS: RoleGroup[] = [
  {
    group: "time",
    label: "Time & dates",
    roles: [
      { id: "date", label: "Date", type: "datetime", multi: false },
      { id: "pickup_date", label: "Pickup date", type: "datetime", multi: false },
      { id: "delivery_date", label: "Delivery date", type: "datetime", multi: false },
      { id: "ship_date", label: "Ship date", type: "datetime", multi: false },
      { id: "hire_date", label: "Hire date", type: "datetime", multi: false },
      { id: "admission_date", label: "Admission date", type: "datetime", multi: false },
      { id: "discharge_date", label: "Discharge date", type: "datetime", multi: false },
      { id: "due_date", label: "Due date", type: "datetime", multi: false },
      { id: "delivery_time", label: "Delivery time", type: "numeric", multi: false },
      { id: "promised_time", label: "Promised time", type: "numeric", multi: false },
      { id: "delay", label: "Delay", type: "numeric", multi: false },
      { id: "wait_time", label: "Wait time", type: "numeric", multi: false },
      { id: "lead_time", label: "Lead time", type: "numeric", multi: false },
    ],
  },
  {
    group: "money",
    label: "Money",
    roles: [
      { id: "revenue", label: "Revenue", type: "numeric", multi: false },
      { id: "price", label: "Price", type: "numeric", multi: false },
      { id: "discount", label: "Discount", type: "numeric", multi: false },
      { id: "salary", label: "Salary", type: "numeric", multi: false },
      { id: "cost", label: "Cost", type: "numeric", multi: true },
      { id: "profit", label: "Profit", type: "numeric", multi: false },
      { id: "margin", label: "Margin", type: "numeric", multi: false },
      { id: "balance", label: "Balance", type: "numeric", multi: false },
    ],
  },
  {
    group: "quantity",
    label: "Quantity & volume",
    roles: [
      { id: "quantity", label: "Quantity", type: "numeric", multi: false },
      { id: "weight", label: "Weight", type: "numeric", multi: false },
      { id: "stops", label: "Stops", type: "numeric", multi: false },
      { id: "emissions", label: "Emissions", type: "numeric", multi: false },
      { id: "utilization", label: "Utilization", type: "numeric", multi: false },
    ],
  },
  {
    group: "location",
    label: "Location",
    roles: [
      { id: "distance", label: "Distance", type: "numeric", multi: false },
      { id: "latitude", label: "Latitude", type: "numeric", multi: true },
      { id: "longitude", label: "Longitude", type: "numeric", multi: true },
      { id: "city", label: "City", type: "categorical", multi: true },
      { id: "region", label: "Region", type: "categorical", multi: false },
      { id: "country", label: "Country", type: "categorical", multi: false },
      { id: "warehouse", label: "Warehouse", type: "categorical", multi: false },
      { id: "route", label: "Route", type: "categorical", multi: false },
    ],
  },
  {
    group: "people",
    label: "People",
    roles: [
      { id: "age", label: "Age", type: "numeric", multi: false },
      { id: "tenure", label: "Tenure", type: "numeric", multi: false },
      { id: "rating", label: "Rating", type: "numeric", multi: false },
      { id: "satisfaction", label: "Satisfaction", type: "numeric", multi: false },
      { id: "experience", label: "Experience", type: "numeric", multi: false },
      { id: "overtime", label: "Overtime", type: "numeric", multi: false },
      { id: "performance_score", label: "Performance score", type: "numeric", multi: false },
      { id: "gender", label: "Gender", type: "categorical", multi: false },
      { id: "job_role", label: "Job role", type: "categorical", multi: false },
      { id: "education", label: "Education", type: "categorical", multi: false },
      { id: "department", label: "Department", type: "categorical", multi: false },
    ],
  },
  {
    group: "operations",
    label: "Operations",
    roles: [
      { id: "vehicle_type", label: "Vehicle type", type: "categorical", multi: false },
      { id: "carrier", label: "Carrier", type: "categorical", multi: false },
      { id: "weather", label: "Weather", type: "categorical", multi: false },
      { id: "traffic", label: "Traffic", type: "categorical", multi: false },
      { id: "priority", label: "Priority", type: "categorical", multi: false },
      { id: "shift", label: "Shift", type: "categorical", multi: false },
      { id: "status", label: "Status", type: "categorical", multi: false },
      { id: "transport_mode", label: "Transport mode", type: "categorical", multi: false },
      { id: "inventory_level", label: "Inventory level", type: "numeric", multi: false },
      { id: "reorder_point", label: "Reorder point", type: "numeric", multi: false },
      { id: "safety_stock", label: "Safety stock", type: "numeric", multi: false },
      { id: "backorder_qty", label: "Backorder quantity", type: "numeric", multi: false },
      { id: "defect_rate", label: "Defect rate", type: "numeric", multi: false },
    ],
  },
  {
    group: "marketing",
    label: "Marketing",
    roles: [
      { id: "impressions", label: "Impressions", type: "numeric", multi: false },
      { id: "clicks", label: "Clicks", type: "numeric", multi: false },
      { id: "conversions", label: "Conversions", type: "numeric", multi: false },
      { id: "leads", label: "Leads", type: "numeric", multi: false },
      { id: "channel", label: "Channel", type: "categorical", multi: false },
      { id: "campaign", label: "Campaign", type: "categorical", multi: false },
      { id: "segment", label: "Segment", type: "categorical", multi: false },
    ],
  },
  {
    group: "health",
    label: "Health",
    roles: [
      { id: "length_of_stay", label: "Length of stay", type: "numeric", multi: false },
      { id: "diagnosis", label: "Diagnosis", type: "categorical", multi: false },
    ],
  },
  {
    group: "identity",
    label: "Identifiers",
    roles: [
      { id: "order_id", label: "Order ID", type: "id", multi: false },
      { id: "customer_id", label: "Customer ID", type: "id", multi: false },
      { id: "employee_id", label: "Employee ID", type: "id", multi: false },
      { id: "patient_id", label: "Patient ID", type: "id", multi: false },
      { id: "driver_id", label: "Driver ID", type: "id", multi: false },
      { id: "vehicle_id", label: "Vehicle ID", type: "id", multi: false },
      { id: "product_id", label: "Product ID", type: "id", multi: false },
      { id: "account_id", label: "Account ID", type: "id", multi: false },
      { id: "doctor_id", label: "Doctor ID", type: "id", multi: false },
      { id: "transaction_id", label: "Transaction ID", type: "id", multi: false },
      { id: "supplier_id", label: "Supplier ID", type: "id", multi: false },
    ],
  },
  {
    group: "category",
    label: "Categories",
    roles: [
      { id: "product", label: "Product", type: "categorical", multi: false },
      { id: "category", label: "Category", type: "categorical", multi: false },
      { id: "transaction_type", label: "Transaction type", type: "categorical", multi: false },
      { id: "payment_method", label: "Payment method", type: "categorical", multi: false },
      { id: "supplier", label: "Supplier", type: "categorical", multi: false },
    ],
  },
  {
    group: "flag",
    label: "Flags",
    roles: [
      { id: "late_flag", label: "Late flag", type: "boolean", multi: false },
      { id: "return_flag", label: "Return flag", type: "boolean", multi: false },
      { id: "attrition_flag", label: "Attrition flag", type: "boolean", multi: false },
      { id: "churn_flag", label: "Churn flag", type: "boolean", multi: false },
      { id: "readmitted_flag", label: "Readmitted flag", type: "boolean", multi: false },
      { id: "holiday_flag", label: "Holiday flag", type: "boolean", multi: false },
      { id: "stockout_flag", label: "Stockout flag", type: "boolean", multi: false },
    ],
  },
];

const LABELS = new Map(ROLE_GROUPS.flatMap((g) => g.roles.map((r) => [r.id, r.label] as const)));

const MULTI = new Set(ROLE_GROUPS.flatMap((g) => g.roles.filter((r) => r.multi).map((r) => r.id)));

export const isMultiRole = (id: string): boolean => MULTI.has(id);

export function roleLabel(id: string): string {
  return LABELS.get(id) ?? id.replace(/_/g, " ");
}

/** Groups containing at least one role valid for a column of the given type. */
export function rolesForType(type: string): RoleGroup[] {
  return ROLE_GROUPS.map((g) => ({ ...g, roles: g.roles.filter((r) => r.type === type) })).filter(
    (g) => g.roles.length > 0,
  );
}
