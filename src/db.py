"""MySQL database layer for idempotent loading, view queries, alerts, and run logs."""

from typing import Any
import mysql.connector
from src.config import Settings
from src.validators import FuelRecord, ServiceRecord


class TelematicsDB:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.conn: Any = None

    def connect(self) -> None:
        self.conn = mysql.connector.connect(
            host=self._settings.mysql_host,
            port=self._settings.mysql_port,
            user=self._settings.mysql_user,
            password=self._settings.mysql_password,
            database=self._settings.mysql_database,
        )

    def close(self) -> None:
        if self.conn and self.conn.is_connected():
            self.conn.close()

    def _require_conn(self) -> Any:
        if self.conn is None or not self.conn.is_connected():
            raise RuntimeError("Database connection is not open.")
        return self.conn

    def start_pipeline_run(self) -> int:
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO ops_pipeline_runs (status) VALUES ('RUNNING')")
            conn.commit()
            return int(cur.lastrowid)
        finally:
            cur.close()

    def finish_pipeline_run(
        self,
        run_id: int,
        rows_ingested: int,
        rows_skipped: int,
        rows_rejected: int,
        status: str,
        error_message: str | None = None,
    ) -> None:
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                """
                UPDATE ops_pipeline_runs
                SET finished_at   = CURRENT_TIMESTAMP,
                    rows_ingested = %s,
                    rows_skipped  = %s,
                    rows_rejected = %s,
                    status        = %s,
                    error_message = %s
                WHERE run_id = %s
                """,
                (rows_ingested, rows_skipped, rows_rejected, status, error_message, run_id),
            )
            conn.commit()
        finally:
            cur.close()

    def get_vehicle_map(self) -> dict[str, int]:
        """Return lowercase vehicle_name -> vehicle_id lookup map."""
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            cur.execute("SELECT vehicle_id, vehicle_name FROM dim_vehicles")
            return {name.strip().lower(): vid for vid, name in cur.fetchall()}
        finally:
            cur.close()

    def insert_fuel_record(self, vehicle_id: int, rec: FuelRecord) -> bool:
        """Insert a fuel log idempotently; returns True if inserted, False if duplicate."""
        conn = self._require_conn()
        row_hash = rec.compute_hash(vehicle_id)
        cur = conn.cursor()
        try:
            cur.execute(
                """
                INSERT IGNORE INTO fact_fuel_logs (
                    vehicle_id, refuel_date, fuel_type, amount_inr, fuel_qty,
                    trip_km, total_odometer_km, is_full_tank, notes, source_row_hash
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    vehicle_id,
                    rec.refuel_date,
                    rec.fuel_type,
                    rec.amount_inr,
                    rec.fuel_qty,
                    rec.trip_km,
                    rec.total_odometer_km,
                    rec.is_full_tank,
                    rec.notes,
                    row_hash,
                ),
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            cur.close()

    def insert_service_record(self, vehicle_id: int, rec: ServiceRecord) -> bool:
        """Insert a service log idempotently; returns True if inserted, False if duplicate."""
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                """
                INSERT IGNORE INTO fact_service_logs (
                    vehicle_id, service_number, service_date, odometer_km,
                    service_cost_inr, service_center, notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    vehicle_id,
                    rec.service_number,
                    rec.service_date,
                    rec.odometer_km,
                    rec.service_cost_inr,
                    rec.service_center,
                    rec.notes,
                ),
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            cur.close()

    def fetch_view(self, query: str) -> tuple[list[str], list[tuple[Any, ...]]]:
        """Fetch column headers and rows from an analytical SQL view."""
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            cur.execute(query)
            headers = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return headers, rows
        finally:
            cur.close()

    def get_monthly_summary_rows(self, billing_month: str) -> list[dict[str, Any]]:
        """Fetch monthly KPI summary rows joined with owner_email for a YYYY-MM month."""
        conn = self._require_conn()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                """
                SELECT m.*, v.owner_email
                FROM vw_monthly_kpi_summary m
                JOIN dim_vehicles v ON m.vehicle_id = v.vehicle_id
                WHERE m.billing_month = %s
                ORDER BY m.vehicle_name
                """,
                (billing_month,),
            )
            return list(cur.fetchall())
        finally:
            cur.close()

    def get_service_due_rows(self) -> list[dict[str, Any]]:
        """Fetch predictive service countdown rows for all vehicles."""
        conn = self._require_conn()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(
                """
                SELECT *
                FROM vw_service_due_status
                ORDER BY vehicle_name
                """
            )
            return list(cur.fetchall())
        finally:
            cur.close()

    def was_alert_sent_recently(
        self,
        vehicle_id: int,
        alert_type: str,
        cycle_key: str,
        cooldown_days: int | None = None,
    ) -> bool:
        """Check ops_alert_history to prevent duplicate or too-frequent alert emails."""
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            if cooldown_days is None:
                cur.execute(
                    """
                    SELECT 1 FROM ops_alert_history
                    WHERE vehicle_id = %s
                      AND alert_type = %s
                      AND cycle_key  = %s
                      AND status     = 'SENT'
                    LIMIT 1
                    """,
                    (vehicle_id, alert_type, cycle_key),
                )
            else:
                cur.execute(
                    """
                    SELECT 1 FROM ops_alert_history
                    WHERE vehicle_id = %s
                      AND alert_type = %s
                      AND cycle_key  = %s
                      AND status     = 'SENT'
                      AND sent_at   >= DATE_SUB(NOW(), INTERVAL %s DAY)
                    LIMIT 1
                    """,
                    (vehicle_id, alert_type, cycle_key, int(cooldown_days)),
                )
            return cur.fetchone() is not None
        finally:
            cur.close()

    def log_alert_event(
        self,
        vehicle_id: int,
        alert_type: str,
        cycle_key: str,
        status: str,
        details: str | None = None,
    ) -> None:
        """Record a SENT or FAILED alert attempt in ops_alert_history."""
        conn = self._require_conn()
        cur = conn.cursor()
        try:
            cur.execute(
                """
                INSERT INTO ops_alert_history (
                    vehicle_id, alert_type, cycle_key, status, details
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    vehicle_id,
                    alert_type,
                    cycle_key,
                    status,
                    details[:255] if details else None,
                ),
            )
            conn.commit()
        finally:
            cur.close()
