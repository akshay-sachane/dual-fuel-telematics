"""HTML email builder and SMTP delivery client for telematics alerts."""

from email.message import EmailMessage
from html import escape
import smtplib
from typing import Any
from src.config import Settings


def _fmt_inr_html(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"&#8377;{float(value):,.2f}"


def _fmt_inr_text(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"Rs {float(value):,.2f}"


def _fmt_dec(value: Any, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{float(value):,.2f}{suffix}"


def _fmt_int(value: Any, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{int(value):,}{suffix}"


def build_monthly_summary_email(row: dict[str, Any]) -> tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body) for a monthly KPI row."""
    vehicle = str(row["vehicle_name"])
    month = str(row["billing_month"])
    total_km = float(row.get("total_km") or 0)
    baseline_note = (
        "Baseline refill month: mileage and Rs/km start on your next refill."
        if total_km == 0
        else ""
    )

    subject = f"[{vehicle}] Monthly Fuel & Cost Summary - {month}"

    text_lines = [
        f"Monthly Fuel & Cost Summary ({month})",
        f"Vehicle: {vehicle}",
        "-" * 48,
        f"Refills Logged:      {int(row['refill_count'])}",
        f"Total Fuel Spend:    {_fmt_inr_text(row['total_spend_inr'])}",
        f"  - CNG Spend:       {_fmt_inr_text(row['cng_spend_inr'])}",
        f"  - Petrol Spend:    {_fmt_inr_text(row['petrol_spend_inr'])}",
        f"Measured Distance:   {_fmt_dec(row['total_km'], ' km')} (CNG: {_fmt_dec(row['cng_km'], ' km')} | Petrol: {_fmt_dec(row['petrol_km'], ' km')})",
        f"Avg CNG Mileage:     {_fmt_dec(row['avg_cng_km_per_kg'], ' km/kg')}",
        f"Avg Petrol Mileage:  {_fmt_dec(row['avg_petrol_km_per_ltr'], ' km/L')}",
        f"CNG Cost / km:       {_fmt_inr_text(row['cng_cost_per_km_inr'])}",
        f"Petrol Cost / km:    {_fmt_inr_text(row['petrol_cost_per_km_inr'])}",
        f"Blended Cost / km:   {_fmt_inr_text(row['blended_cost_per_km_inr'])}",
        f"Est. CNG Savings:    {_fmt_inr_text(row['est_cng_savings_inr'])}",
    ]
    if baseline_note:
        text_lines.append("")
        text_lines.append(f"Note: {baseline_note}")
    text_body = "\n".join(text_lines)

    note_html = (
        f"<p style='margin-top:14px;padding:10px 12px;background:#fef3c7;"
        f"color:#92400e;border-radius:6px;font-size:13px;'>{escape(baseline_note)}</p>"
        if baseline_note
        else ""
    )

    html_body = f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:20px;background:#f3f4f6;font-family:Segoe UI,Arial,sans-serif;color:#111827;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:10px;overflow:hidden;border:1px solid #e5e7eb;">
    <div style="background:#111827;color:#ffffff;padding:20px 24px;">
      <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:#9ca3af;">Dual-Fuel Telematics Report</div>
      <h2 style="margin:6px 0 0;font-size:20px;">{escape(vehicle)}</h2>
      <div style="margin-top:4px;font-size:14px;color:#d1d5db;">Billing Month: {escape(month)}</div>
    </div>
    <div style="padding:20px 24px;">
      <table style="width:100%;border-collapse:collapse;font-size:14px;">
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Total Fuel Spend ({int(row['refill_count'])} refills)</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;font-weight:700;font-size:16px;">{_fmt_inr_html(row['total_spend_inr'])}</td>
        </tr>
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">CNG Spend / Petrol Spend</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;">{_fmt_inr_html(row['cng_spend_inr'])} / {_fmt_inr_html(row['petrol_spend_inr'])}</td>
        </tr>
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Measured Distance (CNG / Petrol)</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;">{_fmt_dec(row['total_km'], ' km')} ({_fmt_dec(row['cng_km'])} / {_fmt_dec(row['petrol_km'])})</td>
        </tr>
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Avg Mileage (CNG / Petrol)</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;">{_fmt_dec(row['avg_cng_km_per_kg'], ' km/kg')} / {_fmt_dec(row['avg_petrol_km_per_ltr'], ' km/L')}</td>
        </tr>
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Cost per km (CNG / Petrol / Blended)</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;">{_fmt_inr_html(row['cng_cost_per_km_inr'])} / {_fmt_inr_html(row['petrol_cost_per_km_inr'])} / {_fmt_inr_html(row['blended_cost_per_km_inr'])}</td>
        </tr>
        <tr>
          <td style="padding:10px 0;color:#065f46;font-weight:600;">Estimated CNG Savings</td>
          <td style="padding:10px 0;text-align:right;color:#065f46;font-weight:700;">{_fmt_inr_html(row['est_cng_savings_inr'])}</td>
        </tr>
      </table>
      {note_html}
    </div>
    <div style="background:#f9fafb;padding:12px 24px;font-size:12px;color:#6b7280;border-top:1px solid #e5e7eb;">
      Generated automatically from MySQL warehouse (vw_monthly_kpi_summary).
    </div>
  </div>
</body>
</html>"""

    return subject, text_body, html_body


def build_service_reminder_email(row: dict[str, Any]) -> tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body) for a service due row."""
    vehicle = str(row["vehicle_name"])
    status = str(row["service_status"])
    next_svc = int(row["next_service_number"])

    badge_color = "#b91c1c" if status == "OVERDUE" else ("#15803d" if status == "OK" else "#d97706")
    subject = f"[{status}] Service #{next_svc} Reminder - {vehicle}"

    text_body = "\n".join([
        f"Service Reminder ({status})",
        f"Vehicle:          {vehicle}",
        f"Next Service:     #{next_svc}",
        f"Current Odometer: {_fmt_int(row['current_odometer_km'], ' km')}",
        f"Next Due Odo:     {_fmt_int(row['next_due_odometer_km'], ' km')} ({_fmt_int(row['km_remaining'], ' km remaining')})",
        f"Next Due Date:    {row['next_due_date']} ({_fmt_int(row['days_remaining'], ' days remaining')})",
        f"Last Service:     #{int(row['last_service_number'])} on {row['last_service_date']} at {_fmt_int(row['last_service_odometer_km'], ' km')}",
    ])

    html_body = f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:20px;background:#f3f4f6;font-family:Segoe UI,Arial,sans-serif;color:#111827;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:10px;overflow:hidden;border:1px solid #e5e7eb;">
    <div style="background:#111827;color:#ffffff;padding:20px 24px;">
      <span style="display:inline-block;padding:3px 10px;border-radius:999px;background:{badge_color};color:#ffffff;font-size:12px;font-weight:700;">{escape(status)}</span>
      <h2 style="margin:10px 0 0;font-size:20px;">{escape(vehicle)}</h2>
      <div style="margin-top:4px;font-size:14px;color:#d1d5db;">Service #{next_svc} Maintenance Countdown</div>
    </div>
    <div style="padding:20px 24px;">
      <table style="width:100%;border-collapse:collapse;font-size:14px;">
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Current Odometer</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;font-weight:600;">{_fmt_int(row['current_odometer_km'], ' km')}</td>
        </tr>
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Next Service Due Odometer</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;">{_fmt_int(row['next_due_odometer_km'], ' km')} ({_fmt_int(row['km_remaining'], ' km left')})</td>
        </tr>
        <tr>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;color:#4b5563;">Next Service Due Date</td>
          <td style="padding:8px 0;border-bottom:1px solid #e5e7eb;text-align:right;">{escape(str(row['next_due_date']))} ({_fmt_int(row['days_remaining'], ' days left')})</td>
        </tr>
        <tr>
          <td style="padding:8px 0;color:#4b5563;">Last Completed Service</td>
          <td style="padding:8px 0;text-align:right;">#{int(row['last_service_number'])} on {escape(str(row['last_service_date']))} ({_fmt_int(row['last_service_odometer_km'], ' km')})</td>
        </tr>
      </table>
    </div>
    <div style="background:#f9fafb;padding:12px 24px;font-size:12px;color:#6b7280;border-top:1px solid #e5e7eb;">
      Generated automatically from MySQL warehouse (vw_service_due_status). Reminders are throttled to once every 7 days.
    </div>
  </div>
</body>
</html>"""

    return subject, text_body, html_body


class EmailNotifier:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send_email(
        self, to_email: str, subject: str, text_body: str, html_body: str
    ) -> None:
        if not self._settings.smtp_user or not self._settings.smtp_password:
            raise ValueError("SMTP_USER and SMTP_PASSWORD must be configured in .env.")

        msg = EmailMessage()
        msg["From"] = self._settings.smtp_user
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        with smtplib.SMTP(
            self._settings.smtp_host, self._settings.smtp_port, timeout=20
        ) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(self._settings.smtp_user, self._settings.smtp_password)
            server.send_message(msg)
