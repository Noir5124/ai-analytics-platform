from dataclasses import dataclass, field
from typing import Literal

ColumnType = Literal["numeric", "datetime", "categorical", "id", "text", "boolean"]

ROLE_GROUPS: tuple[str, ...] = (
    "time", "money", "quantity", "location", "people", "operations",
    "marketing", "health", "identity", "category", "flag",
)


@dataclass(frozen=True)
class RoleSpec:
    expected_type: ColumnType
    non_negative: bool = False
    multi: bool = False  # several columns may hold this role
    group: str = field(kw_only=True)  # how the UI groups the role dropdown
    value_range: tuple[float, float] | None = None  # inclusive bounds every value must fall within


def _roles() -> dict[str, RoleSpec]:
    roles: dict[str, RoleSpec] = {}

    def add(names: str, spec_type: ColumnType, group: str, *, non_negative: bool = False, multi: bool = False,
            value_range: tuple[float, float] | None = None) -> None:
        for name in names.split():
            roles[name] = RoleSpec(spec_type, non_negative, multi, value_range, group=group)

    add("date pickup_date delivery_date ship_date hire_date admission_date discharge_date due_date",
        "datetime", "time")
    add("delivery_time promised_time delay wait_time lead_time", "numeric", "time", non_negative=True)
    add("revenue price discount salary", "numeric", "money", non_negative=True)
    add("cost", "numeric", "money", non_negative=True, multi=True)
    add("profit margin balance", "numeric", "money")
    add("quantity weight stops emissions utilization", "numeric", "quantity", non_negative=True)
    add("distance", "numeric", "location", non_negative=True)
    add("latitude", "numeric", "location", multi=True, value_range=(-90, 90))
    add("longitude", "numeric", "location", multi=True, value_range=(-180, 180))
    add("city", "categorical", "location", multi=True)
    add("region country warehouse route", "categorical", "location")
    add("age tenure rating satisfaction experience overtime performance_score",
        "numeric", "people", non_negative=True)
    add("gender job_role education department", "categorical", "people")
    add("inventory_level reorder_point safety_stock backorder_qty defect_rate", "numeric", "operations",
        non_negative=True)
    add("vehicle_type carrier weather traffic priority shift status transport_mode", "categorical", "operations")
    add("impressions clicks conversions leads", "numeric", "marketing", non_negative=True)
    add("channel campaign segment", "categorical", "marketing")
    add("length_of_stay", "numeric", "health", non_negative=True)
    add("diagnosis", "categorical", "health")
    add("order_id customer_id employee_id patient_id driver_id vehicle_id product_id account_id "
        "doctor_id transaction_id supplier_id", "id", "identity")
    add("product category transaction_type payment_method supplier", "categorical", "category")
    add("late_flag return_flag attrition_flag churn_flag readmitted_flag holiday_flag stockout_flag", "boolean", "flag")
    return roles


ROLES: dict[str, RoleSpec] = _roles()


# Roles whose values add up meaningfully across rows (everything else is averaged when aggregated).
ADDITIVE_ROLES: frozenset[str] = frozenset({
    "revenue", "cost", "profit", "quantity", "weight", "distance", "stops", "emissions", "salary", "overtime",
    "backorder_qty", "impressions", "clicks", "conversions", "leads",
})
