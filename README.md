# Dual-Fuel Vehicle Telematics ETL & Alerting Pipeline

[![Tests](https://github.com/akshay-sachane/dual-fuel-telematics/actions/workflows/ci.yml/badge.svg)](https://github.com/akshay-sachane/dual-fuel-telematics/actions/workflows/ci.yml)

A production-grade, modular Python + MySQL data engineering pipeline that automates dual-fuel (CNG & Petrol) vehicle expense tracking, mileage analytics, predictive service countdowns, and stateful HTML email reporting.

## Architecture

```text
[Mobile / Google Sheets]
  Fuel_Input & Service_Input
            |
            v  (Service Account API - gspread)
[Python 3.10 ETL Engine]
  - Schema & currency/date validation (src/validators.py)
  - Deterministic SHA-256 row hashing for idempotency
  - Batch audit logging (ops_pipeline_runs)
            |
            v  (INSERT IGNORE)
[MySQL 8.0 3NF Warehouse: vehicle_telematics]
  - Tables: dim_vehicles, fact_fuel_logs, fact_service_logs,
            ops_pipeline_runs, ops_alert_history
  - Views:  vw_fuel_enriched, vw_monthly_kpi_summary,
            vw_service_due_status
            |
      +-----+-----------------------------+
      |                                   |
      v (Write-back sync)                 v (Stateful SMTP alerts)
[Google Sheets Auto_* Dashboards]   [Gmail HTML Reports & Reminders]
  - Auto_Fuel_Analytics               - Monthly Fuel & Cost Summary
  - Auto_Monthly_Summary              - 7-Day Throttled Service Alerts
  - Auto_Service_Status
```

## Key Engineering Features

* **Idempotent Ingestion:** Every fuel record generates a deterministic 64-char SHA-256 `source_row_hash` paired with MySQL `INSERT IGNORE`, guaranteeing zero duplicate rows across reruns.
* **3NF Relational Modeling & SQL Analytics:** Analytical KPIs - tank-level mileage, blended cost per km, estimated CNG savings, cumulative spend, and odometer/date-based service countdowns - are computed directly in MySQL views (`vw_fuel_enriched`, `vw_monthly_kpi_summary`, `vw_service_due_status`).
* **Defensive Input Validation:** Normalizes messy mobile entries (currency symbols, commas, multiple date formats, blank rows) and isolates bad rows (`PARTIAL` run status) without crashing the batch.
* **Stateful Email Alerting & Throttling:** Sends styled HTML + plain-text emails via Gmail STARTTLS and tracks delivery state in `ops_alert_history` to prevent duplicate monthly reports and enforce a 7-day cooldown on service reminders.
* **Automated Operations & Testing:** Covered by 12 `pytest` unit tests (with GitHub Actions CI) and scheduled daily via Windows Task Scheduler (`scripts/run_daily_job.ps1`) with monthly rotating logs.

## Project Structure

```text
dual-fuel-telematics/
|-- .github/workflows/
|   +-- ci.yml              # GitHub Actions CI workflow (pytest)
|-- sql/                    # MySQL 8.0 DDL schema and analytical views
|-- src/
|   |-- config.py           # Environment & credential loader (.env)
|   |-- validators.py       # Parsing, business rules, SHA-256 hashing
|   |-- db.py               # MySQL connector, idempotent inserts, audit queries
|   |-- sheets_client.py    # Least-privilege Google Sheets API wrapper
|   |-- etl_pipeline.py     # Main Extract -> Validate -> Load -> Sync orchestrator
|   |-- notifier.py         # HTML/plain-text email templates & SMTP client
|   +-- alerts.py           # Monthly report & 7-day throttled service engine
|-- scripts/
|   +-- run_daily_job.ps1   # Scheduled runner script with rotating logs
|-- tests/
|   +-- test_pipeline.py    # Unit tests (pytest)
|-- .env.example            # Safe configuration template
|-- requirements.txt
+-- README.md
```

## Quickstart

1. **Create and activate a virtual environment (Python 3.10+):**
   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **Configure environment variables:**
   Copy `.env.example` to `.env`, add your MySQL, Google Sheets, and Gmail App Password values, and place your Service Account JSON key at `secrets/google_service_account.json`.
3. **Initialize the database:**
   Execute the DDL and view scripts in `sql/` against your MySQL 8.0 instance.
4. **Run tests, ETL sync, and alerts:**
   ```powershell
   python -m pytest -v
   python -m src.etl_pipeline
   python -m src.alerts --dry-run
   ```
