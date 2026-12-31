"""End-to-end ETL pipeline syncing Google Sheets <-> MySQL vehicle_telematics."""

import logging
import sys
from src.config import load_settings
from src.db import TelematicsDB
from src.sheets_client import SheetsClient
from src.validators import (
    is_blank_row,
    validate_fuel_row,
    validate_service_row,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

FUEL_INPUT_TAB = "Fuel_Input"
SERVICE_INPUT_TAB = "Service_Input"

ANALYTICS_SYNC_MAP = [
    (
        "Auto_Fuel_Analytics",
        """
        SELECT log_id, vehicle_name, refuel_date, fuel_type, amount_inr,
               fuel_qty, unit_price_inr, trip_km, total_odometer_km,
               is_full_tank, tank_mileage_km_per_unit, tank_cost_per_km_inr,
               cumulative_fuel_spend_inr, cumulative_total_spend_inr
        FROM vw_fuel_enriched
        ORDER BY refuel_date, log_id
        """,
    ),
    (
        "Auto_Monthly_Summary",
        """
        SELECT vehicle_name, billing_month, refill_count, total_spend_inr,
               cng_spend_inr, petrol_spend_inr, cng_km, petrol_km, total_km,
               avg_cng_km_per_kg, avg_petrol_km_per_ltr,
               cng_cost_per_km_inr, petrol_cost_per_km_inr,
               blended_cost_per_km_inr, est_cng_savings_inr
        FROM vw_monthly_kpi_summary
        ORDER BY billing_month, vehicle_name
        """,
    ),
    (
        "Auto_Service_Status",
        """
        SELECT vehicle_name, last_service_number, last_service_date,
               last_service_odometer_km, current_odometer_km,
               next_service_number, next_due_odometer_km, next_due_date,
               km_remaining, days_remaining, service_status,
               should_trigger_alert
        FROM vw_service_due_status
        ORDER BY vehicle_name
        """,
    ),
]


def run_pipeline() -> int:
    settings = load_settings()
    db = TelematicsDB(settings)
    run_id: int | None = None
    ingested = 0
    skipped = 0
    rejected = 0
    errors: list[str] = []

    try:
        logger.info("Connecting to MySQL database '%s'...", settings.mysql_database)
        db.connect()
        run_id = db.start_pipeline_run()
        vehicle_map = db.get_vehicle_map()

        logger.info("Authenticating to Google Sheets API...")
        sheets = SheetsClient(
            settings.google_service_account_path,
            settings.google_spreadsheet_id,
        )

        # 1. Extract, validate & load Fuel_Input
        fuel_rows = sheets.read_tab_records(FUEL_INPUT_TAB)
        logger.info("Read %d row(s) from %s.", len(fuel_rows), FUEL_INPUT_TAB)
        for idx, raw_row in enumerate(fuel_rows, start=2):
            if is_blank_row(raw_row):
                continue
            try:
                rec = validate_fuel_row(raw_row)
                vid = vehicle_map.get(rec.vehicle_name.lower())
                if vid is None:
                    raise ValueError(
                        f"Unknown vehicle '{rec.vehicle_name}'. Add it to dim_vehicles first."
                    )
                if db.insert_fuel_record(vid, rec):
                    ingested += 1
                    logger.info(
                        "Fuel row %d INGESTED: %s | %s | Rs %s",
                        idx, rec.refuel_date, rec.fuel_type, rec.amount_inr,
                    )
                else:
                    skipped += 1
                    logger.info("Fuel row %d SKIPPED (duplicate).", idx)
            except Exception as exc:
                rejected += 1
                msg = f"{FUEL_INPUT_TAB} row {idx}: {exc}"
                errors.append(msg)
                logger.warning("REJECTED -> %s", msg)

        # 2. Extract, validate & load Service_Input
        service_rows = sheets.read_tab_records(SERVICE_INPUT_TAB)
        logger.info("Read %d row(s) from %s.", len(service_rows), SERVICE_INPUT_TAB)
        for idx, raw_row in enumerate(service_rows, start=2):
            if is_blank_row(raw_row):
                continue
            try:
                rec = validate_service_row(raw_row)
                vid = vehicle_map.get(rec.vehicle_name.lower())
                if vid is None:
                    raise ValueError(
                        f"Unknown vehicle '{rec.vehicle_name}'. Add it to dim_vehicles first."
                    )
                if db.insert_service_record(vid, rec):
                    ingested += 1
                    logger.info(
                        "Service row %d INGESTED: #%d on %s (%d km)",
                        idx, rec.service_number, rec.service_date, rec.odometer_km,
                    )
                else:
                    skipped += 1
                    logger.info("Service row %d SKIPPED (duplicate).", idx)
            except Exception as exc:
                rejected += 1
                msg = f"{SERVICE_INPUT_TAB} row {idx}: {exc}"
                errors.append(msg)
                logger.warning("REJECTED -> %s", msg)

        # 3. Write MySQL analytical views back to Google Sheets Auto_* tabs
        for tab_name, query in ANALYTICS_SYNC_MAP:
            headers, data_rows = db.fetch_view(query)
            sheets.overwrite_tab(tab_name, headers, data_rows)
            logger.info("Synced %d row(s) -> %s", len(data_rows), tab_name)

        status = "PARTIAL" if rejected > 0 else "SUCCESS"
        error_summary = "; ".join(errors) if errors else None
        db.finish_pipeline_run(run_id, ingested, skipped, rejected, status, error_summary)

        logger.info(
            "Pipeline finished [%s] | ingested=%d skipped=%d rejected=%d",
            status, ingested, skipped, rejected,
        )
        return 0 if status == "SUCCESS" else 2

    except Exception as exc:
        logger.exception("Pipeline FAILED: %s", exc)
        if run_id is not None:
            try:
                db.finish_pipeline_run(
                    run_id, ingested, skipped, rejected, "FAILED", str(exc)
                )
            except Exception:
                logger.exception("Could not update ops_pipeline_runs after failure.")
        return 1

    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(run_pipeline())
