"""Stateful alert engine for monthly fuel reports and weekly-throttled service reminders."""

import argparse
from datetime import date, datetime
import logging
import sys
from src.config import load_settings
from src.db import TelematicsDB
from src.notifier import (
    EmailNotifier,
    build_monthly_summary_email,
    build_service_reminder_email,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

SERVICE_ALERT_COOLDOWN_DAYS = 7


def previous_billing_month(today: date | None = None) -> str:
    """Return the previous completed calendar month as YYYY-MM."""
    ref = today or date.today()
    if ref.month == 1:
        return f"{ref.year - 1}-12"
    return f"{ref.year}-{ref.month - 1:02d}"


def _validate_month(month_str: str) -> str:
    try:
        datetime.strptime(month_str, "%Y-%m")
    except ValueError as exc:
        raise ValueError(f"Invalid --month '{month_str}'. Use YYYY-MM.") from exc
    return month_str


def process_monthly_summaries(
    db: TelematicsDB,
    notifier: EmailNotifier,
    billing_month: str,
    dry_run: bool = False,
    force: bool = False,
) -> tuple[int, int, int]:
    sent = skipped = failed = 0
    rows = db.get_monthly_summary_rows(billing_month)
    if not rows:
        logger.info("No fuel logs found for %s; skipping monthly summary.", billing_month)
        return sent, skipped, failed

    for row in rows:
        vid = int(row["vehicle_id"])
        vehicle = str(row["vehicle_name"])
        to_email = str(row.get("owner_email") or "").strip()

        if not force and db.was_alert_sent_recently(
            vid, "MONTHLY_SUMMARY", billing_month, cooldown_days=None
        ):
            skipped += 1
            logger.info("MONTHLY_SUMMARY SKIPPED (already sent) | %s | %s", vehicle, billing_month)
            continue

        subject, text_body, html_body = build_monthly_summary_email(row)
        if dry_run:
            skipped += 1
            logger.info("DRY-RUN would send MONTHLY_SUMMARY | %s -> %s | %s", vehicle, to_email, subject)
            continue

        try:
            if not to_email:
                raise ValueError(f"Missing owner_email for vehicle_id={vid}")
            notifier.send_email(to_email, subject, text_body, html_body)
            db.log_alert_event(vid, "MONTHLY_SUMMARY", billing_month, "SENT", subject)
            sent += 1
            logger.info("MONTHLY_SUMMARY SENT | %s | %s", vehicle, billing_month)
        except Exception as exc:
            failed += 1
            db.log_alert_event(vid, "MONTHLY_SUMMARY", billing_month, "FAILED", str(exc))
            logger.error("MONTHLY_SUMMARY FAILED | %s | %s", vehicle, exc)

    return sent, skipped, failed


def process_service_reminders(
    db: TelematicsDB,
    notifier: EmailNotifier,
    dry_run: bool = False,
    force: bool = False,
) -> tuple[int, int, int]:
    sent = skipped = failed = 0
    rows = db.get_service_due_rows()
    if not rows:
        logger.info("No service history found; skipping service reminders.")
        return sent, skipped, failed

    for row in rows:
        vid = int(row["vehicle_id"])
        vehicle = str(row["vehicle_name"])
        status = str(row["service_status"])
        to_email = str(row.get("owner_email") or "").strip()
        should_alert = int(row.get("should_trigger_alert") or 0) == 1
        cycle_key = f"SVC-{int(row['next_service_number'])}"

        if not should_alert:
            skipped += 1
            logger.info(
                "SERVICE_REMINDER NOT DUE | %s | status=%s | km_left=%s | days_left=%s",
                vehicle, status, row["km_remaining"], row["days_remaining"],
            )
            continue

        if not force and db.was_alert_sent_recently(
            vid, "SERVICE_REMINDER", cycle_key, cooldown_days=SERVICE_ALERT_COOLDOWN_DAYS
        ):
            skipped += 1
            logger.info(
                "SERVICE_REMINDER SKIPPED (7-day cooldown) | %s | %s", vehicle, cycle_key
            )
            continue

        subject, text_body, html_body = build_service_reminder_email(row)
        if dry_run:
            skipped += 1
            logger.info("DRY-RUN would send SERVICE_REMINDER | %s -> %s | %s", vehicle, to_email, subject)
            continue

        try:
            if not to_email:
                raise ValueError(f"Missing owner_email for vehicle_id={vid}")
            notifier.send_email(to_email, subject, text_body, html_body)
            db.log_alert_event(vid, "SERVICE_REMINDER", cycle_key, "SENT", subject)
            sent += 1
            logger.info("SERVICE_REMINDER SENT | %s | %s (%s)", vehicle, cycle_key, status)
        except Exception as exc:
            failed += 1
            db.log_alert_event(vid, "SERVICE_REMINDER", cycle_key, "FAILED", str(exc))
            logger.error("SERVICE_REMINDER FAILED | %s | %s", vehicle, exc)

    return sent, skipped, failed


def run_alerts(
    billing_month: str | None = None,
    only: str = "all",
    dry_run: bool = False,
    force: bool = False,
) -> int:
    target_month = _validate_month(billing_month) if billing_month else previous_billing_month()
    settings = load_settings()
    db = TelematicsDB(settings)
    notifier = EmailNotifier(settings)

    total_sent = total_skipped = total_failed = 0
    try:
        db.connect()
        if only in ("all", "monthly"):
            s, sk, f = process_monthly_summaries(db, notifier, target_month, dry_run, force)
            total_sent += s
            total_skipped += sk
            total_failed += f

        if only in ("all", "service"):
            s, sk, f = process_service_reminders(db, notifier, dry_run, force)
            total_sent += s
            total_skipped += sk
            total_failed += f

        logger.info(
            "Alerts finished | sent=%d skipped=%d failed=%d",
            total_sent, total_skipped, total_failed,
        )
        return 0 if total_failed == 0 else 1
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run vehicle telematics email alerts.")
    parser.add_argument(
        "--month",
        help="Override target billing month (YYYY-MM). Defaults to previous calendar month.",
    )
    parser.add_argument(
        "--only",
        choices=("all", "monthly", "service"),
        default="all",
        help="Run only monthly summaries, only service reminders, or all.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log actions without sending emails or updating ops_alert_history.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass ops_alert_history duplicate/cooldown checks.",
    )
    args = parser.parse_args()
    return run_alerts(
        billing_month=args.month,
        only=args.only,
        dry_run=args.dry_run,
        force=args.force,
    )


if __name__ == "__main__":
    sys.exit(main())
