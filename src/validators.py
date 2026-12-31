"""Input parsing, schema validation, and SHA-256 row hashing."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import re
from typing import Any


@dataclass(frozen=True)
class FuelRecord:
    vehicle_name: str
    refuel_date: date
    fuel_type: str
    amount_inr: Decimal
    fuel_qty: Decimal
    trip_km: Decimal
    total_odometer_km: int
    is_full_tank: int
    notes: str | None

    def compute_hash(self, vehicle_id: int) -> str:
        """Deterministic SHA-256 hash preventing duplicate imports across reruns."""
        raw = "|".join([
            str(vehicle_id),
            self.refuel_date.isoformat(),
            self.fuel_type,
            f"{self.amount_inr:.2f}",
            f"{self.fuel_qty:.2f}",
            str(self.total_odometer_km),
        ])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ServiceRecord:
    vehicle_name: str
    service_number: int
    service_date: date
    odometer_km: int
    service_cost_inr: Decimal
    service_center: str | None
    notes: str | None


DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
)


def is_blank_row(row: dict[str, Any]) -> bool:
    """Ignore empty rows or rows holding only blank dropdown values."""
    return all((str(v).strip() if v is not None else "") == "" for v in row.values())


def _clean_text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def parse_date(value: Any, field_name: str) -> date:
    raw = _clean_text(value)
    if not raw:
        raise ValueError(f"{field_name} is required.")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid {field_name} '{raw}'. Use YYYY-MM-DD.")


def parse_decimal(value: Any, field_name: str, allow_blank_zero: bool = False) -> Decimal:
    raw = _clean_text(value)
    if not raw:
        if allow_blank_zero:
            return Decimal("0.00")
        raise ValueError(f"{field_name} is required.")
    cleaned = re.sub(r"[\u20b9,\s]|^rs\.?", "", raw, flags=re.IGNORECASE)
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid number for {field_name}: '{raw}'") from exc
    if not dec.is_finite():
        raise ValueError(f"Invalid number for {field_name}: '{raw}'")
    return dec


def parse_int(value: Any, field_name: str) -> int:
    dec = parse_decimal(value, field_name)
    if dec != int(dec):
        raise ValueError(f"{field_name} must be a whole number, got '{value}'.")
    return int(dec)


def parse_full_tank(value: Any) -> int:
    raw = _clean_text(value).upper()
    if raw in ("YES", "Y", "TRUE", "1", "FULL"):
        return 1
    if raw in ("NO", "N", "FALSE", "0", "PARTIAL"):
        return 0
    raise ValueError(f"Invalid is_full_tank '{value}'. Expected YES or NO.")


def validate_fuel_row(row: dict[str, Any]) -> FuelRecord:
    vehicle_name = _clean_text(row.get("vehicle_name"))
    if not vehicle_name:
        raise ValueError("vehicle_name is required.")

    refuel_date = parse_date(row.get("refuel_date"), "refuel_date")

    fuel_type = _clean_text(row.get("fuel_type")).upper()
    if fuel_type not in ("CNG", "PETROL"):
        raise ValueError(f"Invalid fuel_type '{fuel_type}'. Expected CNG or PETROL.")

    amount_inr = parse_decimal(row.get("amount_inr"), "amount_inr")
    if amount_inr <= 0:
        raise ValueError("amount_inr must be greater than 0.")

    fuel_qty = parse_decimal(row.get("fuel_qty"), "fuel_qty")
    if fuel_qty <= 0:
        raise ValueError("fuel_qty must be greater than 0.")

    trip_km = parse_decimal(row.get("trip_km"), "trip_km", allow_blank_zero=True)
    if trip_km < 0:
        raise ValueError("trip_km cannot be negative.")

    total_odometer_km = parse_int(row.get("total_odometer_km"), "total_odometer_km")
    if total_odometer_km <= 0:
        raise ValueError("total_odometer_km must be greater than 0.")

    is_full_tank = parse_full_tank(row.get("is_full_tank"))
    notes = _clean_text(row.get("notes")) or None

    return FuelRecord(
        vehicle_name=vehicle_name,
        refuel_date=refuel_date,
        fuel_type=fuel_type,
        amount_inr=amount_inr.quantize(Decimal("0.01")),
        fuel_qty=fuel_qty.quantize(Decimal("0.01")),
        trip_km=trip_km.quantize(Decimal("0.01")),
        total_odometer_km=total_odometer_km,
        is_full_tank=is_full_tank,
        notes=notes,
    )


def validate_service_row(row: dict[str, Any]) -> ServiceRecord:
    vehicle_name = _clean_text(row.get("vehicle_name"))
    if not vehicle_name:
        raise ValueError("vehicle_name is required.")

    service_number = parse_int(row.get("service_number"), "service_number")
    if service_number <= 0:
        raise ValueError("service_number must be greater than 0.")

    service_date = parse_date(row.get("service_date"), "service_date")

    odometer_km = parse_int(row.get("odometer_km"), "odometer_km")
    if odometer_km <= 0:
        raise ValueError("odometer_km must be greater than 0.")

    service_cost_inr = parse_decimal(
        row.get("service_cost_inr"), "service_cost_inr", allow_blank_zero=True
    )
    if service_cost_inr < 0:
        raise ValueError("service_cost_inr cannot be negative.")

    service_center = _clean_text(row.get("service_center")) or None
    notes = _clean_text(row.get("notes")) or None

    return ServiceRecord(
        vehicle_name=vehicle_name,
        service_number=service_number,
        service_date=service_date,
        odometer_km=odometer_km,
        service_cost_inr=service_cost_inr.quantize(Decimal("0.01")),
        service_center=service_center,
        notes=notes,
    )
