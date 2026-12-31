"""Unit tests for validators, hashing, billing month logic, and email builders."""

from datetime import date
from decimal import Decimal
import pytest
from src.alerts import previous_billing_month
from src.notifier import build_monthly_summary_email, build_service_reminder_email
from src.validators import is_blank_row, validate_fuel_row, validate_service_row


def test_validate_fuel_row_parses_currency_and_dates() -> None:
    rec = validate_fuel_row({
        "vehicle_name": "Tata Nexon Dark Edition PS CNG",
        "refuel_date": "24/12/2026",
        "fuel_type": "petrol",
        "amount_inr": "\u20b94,392.31",
        "fuel_qty": "39.25",
        "trip_km": "",
        "total_odometer_km": "13200",
        "is_full_tank": "yes",
        "notes": "Adarsh",
    })
    assert rec.refuel_date == date(2026, 12, 24)
    assert rec.fuel_type == "PETROL"
    assert rec.amount_inr == Decimal("4392.31")
    assert rec.trip_km == Decimal("0.00")
    assert rec.is_full_tank == 1


@pytest.mark.parametrize(
    "bad_field,bad_value",
    [
        ("fuel_type", "DIESEL"),
        ("amount_inr", "-100"),
        ("fuel_qty", "0"),
        ("trip_km", "-5"),
        ("total_odometer_km", "13200.5"),
        ("is_full_tank", "MAYBE"),
        ("refuel_date", "not-a-date"),
    ],
)
def test_validate_fuel_row_rejects_invalid_inputs(bad_field: str, bad_value: str) -> None:
    row = {
        "vehicle_name": "Tata Nexon Dark Edition PS CNG",
        "refuel_date": "2026-12-24",
        "fuel_type": "CNG",
        "amount_inr": "1007",
        "fuel_qty": "10.17",
        "trip_km": "0",
        "total_odometer_km": "13200",
        "is_full_tank": "YES",
        "notes": "",
    }
    row[bad_field] = bad_value
    with pytest.raises(ValueError):
        validate_fuel_row(row)


def test_fuel_record_hash_is_deterministic_and_sensitive() -> None:
    base = {
        "vehicle_name": "Tata Nexon Dark Edition PS CNG",
        "refuel_date": "2026-12-24",
        "fuel_type": "CNG",
        "amount_inr": "Rs. 1,007",
        "fuel_qty": "10.17",
        "trip_km": "0",
        "total_odometer_km": "13200",
        "is_full_tank": "YES",
        "notes": "",
    }
    rec1 = validate_fuel_row(base)
    rec2 = validate_fuel_row({**base, "amount_inr": "1007.00"})
    rec3 = validate_fuel_row({**base, "fuel_type": "PETROL"})

    assert len(rec1.compute_hash(1)) == 64
    assert rec1.compute_hash(1) == rec2.compute_hash(1)
    assert rec1.compute_hash(1) != rec3.compute_hash(1)


def test_validate_service_row_and_blank_row() -> None:
    assert is_blank_row({"a": "", "b": "   ", "c": None}) is True
    assert is_blank_row({"a": "", "b": "CNG"}) is False

    svc = validate_service_row({
        "vehicle_name": "Tata Nexon Dark Edition PS CNG",
        "service_number": "3",
        "service_date": "2026-12-17",
        "odometer_km": "13052",
        "service_cost_inr": "",
        "service_center": "Tata Motors",
        "notes": "3rd scheduled service",
    })
    assert svc.service_number == 3
    assert svc.service_cost_inr == Decimal("0.00")


def test_previous_billing_month_rollover() -> None:
    assert previous_billing_month(date(2027, 1, 1)) == "2026-12"
    assert previous_billing_month(date(2027, 3, 15)) == "2027-02"


def test_email_builders_render_expected_content() -> None:
    monthly_row = {
        "vehicle_name": "Tata Nexon Dark Edition PS CNG",
        "billing_month": "2026-12",
        "refill_count": 2,
        "total_spend_inr": Decimal("5399.31"),
        "cng_spend_inr": Decimal("1007.00"),
        "petrol_spend_inr": Decimal("4392.31"),
        "cng_km": Decimal("0.00"),
        "petrol_km": Decimal("0.00"),
        "total_km": Decimal("0.00"),
        "avg_cng_km_per_kg": None,
        "avg_petrol_km_per_ltr": None,
        "cng_cost_per_km_inr": None,
        "petrol_cost_per_km_inr": None,
        "blended_cost_per_km_inr": None,
        "est_cng_savings_inr": None,
    }
    subject, text_body, html_body = build_monthly_summary_email(monthly_row)
    assert "2026-12" in subject
    assert "5,399.31" in text_body
    assert "Baseline refill month" in html_body
    assert "&#8377;5,399.31" in html_body

    service_row = {
        "vehicle_name": "Tata Nexon Dark Edition PS CNG",
        "last_service_number": 3,
        "last_service_date": date(2026, 12, 17),
        "last_service_odometer_km": 13052,
        "current_odometer_km": 19600,
        "next_service_number": 4,
        "next_due_odometer_km": 20052,
        "next_due_date": date(2027, 6, 17),
        "km_remaining": 452,
        "days_remaining": 120,
        "service_status": "DUE_SOON_KM",
    }
    s_sub, s_txt, s_html = build_service_reminder_email(service_row)
    assert "[DUE_SOON_KM]" in s_sub
    assert "Service #4" in s_sub
    assert "452 km" in s_txt
    assert "20,052 km" in s_html
