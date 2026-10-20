from dataclasses import dataclass
from typing import Literal

ColumnType = Literal["numeric", "datetime", "categorical", "id", "text", "boolean"]


@dataclass(frozen=True)
class RoleSpec:
    expected_type: ColumnType
    non_negative: bool = False


ROLES: dict[str, RoleSpec] = {
    "date": RoleSpec("datetime"),
    "revenue": RoleSpec("numeric", True),
    "cost": RoleSpec("numeric", True),
    "profit": RoleSpec("numeric"),
    "price": RoleSpec("numeric", True),
    "quantity": RoleSpec("numeric", True),
    "discount": RoleSpec("numeric", True),
    "salary": RoleSpec("numeric", True),
    "age": RoleSpec("numeric", True),
    "tenure": RoleSpec("numeric", True),
    "rating": RoleSpec("numeric", True),
    "delivery_time": RoleSpec("numeric", True),
    "promised_time": RoleSpec("numeric", True),
    "distance": RoleSpec("numeric", True),
    "order_id": RoleSpec("id"),
    "customer_id": RoleSpec("id"),
    "employee_id": RoleSpec("id"),
    "product": RoleSpec("categorical"),
    "category": RoleSpec("categorical"),
    "region": RoleSpec("categorical"),
    "department": RoleSpec("categorical"),
    "status": RoleSpec("categorical"),
    "channel": RoleSpec("categorical"),
    "campaign": RoleSpec("categorical"),
    "gender": RoleSpec("categorical"),
    "patient_id": RoleSpec("id"),
    "diagnosis": RoleSpec("categorical"),
    "length_of_stay": RoleSpec("numeric", True),
}
