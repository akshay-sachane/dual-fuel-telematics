\# Dual-Fuel Vehicle Telematics ETL \& Alerting Pipeline

[![Tests](https://github.com/akshay-sachane/dual-fuel-telematics/actions/workflows/ci.yml/badge.svg)](https://github.com/akshay-sachane/dual-fuel-telematics/actions/workflows/ci.yml)

A production-grade, modular Python + MySQL data engineering pipeline that automates dual-fuel (CNG \& Petrol) vehicle expense tracking, mileage analytics, predictive service countdowns, and stateful HTML email reporting.



\## Architecture



```text

\[Mobile / Google Sheets]

&#x20; Fuel\_Input \& Service\_Input

&#x20;           |

&#x20;           v  (Service Account API - gspread)

\[Python 3.10 ETL Engine]

&#x20; - Schema \& currency/date validation (src/validators.py)

&#x20; - Deterministic SHA-256 row hashing for idempotency

&#x20; - Batch audit logging (ops\_pipeline\_runs)

&#x20;           |

&#x20;           v  (INSERT IGNORE)

\[MySQL 8.0 3NF Warehouse: vehicle\_telematics]

&#x20; - Tables: dim\_vehicles, fact\_fuel\_logs, fact\_service\_logs,

&#x20;           ops\_pipeline\_runs, ops\_alert\_history

&#x20; - Views:  vw\_fuel\_enriched, vw\_monthly\_kpi\_summary,

&#x20;           vw\_service\_due\_status

&#x20;           |

&#x20;     +-----+-----------------------------+

&#x20;     |                                   |

&#x20;     v (Write-back sync)                 v (Stateful SMTP alerts)

\[Google Sheets Auto\_\* Dashboards]   \[Gmail HTML Reports \& Reminders]

&#x20; - Auto\_Fuel\_Analytics               - Monthly Fuel \& Cost Summary

&#x20; - Auto\_Monthly\_Summary              - 7-Day Throttled Service Alerts

&#x20; - Auto\_Service\_Status

```



\## Key Engineering Features



\* \*\*Idempotent Ingestion:\*\* Every fuel record generates a deterministic 64-char SHA-256 `source\_row\_hash` paired with MySQL `INSERT IGNORE`, guaranteeing zero duplicate rows across reruns.

\* \*\*3NF Relational Modeling \& SQL Analytics:\*\* Analytical KPIs—tank-level mileage, blended cost per km, estimated CNG savings, cumulative spend, and odometer/date-based service countdowns—are computed directly in MySQL views (`vw\_fuel\_enriched`, `vw\_monthly\_kpi\_summary`, `vw\_service\_due\_status`).

\* \*\*Defensive Input Validation:\*\* Normalizes messy mobile entries (currency symbols, commas, multiple date formats, blank rows) and isolates bad rows (`PARTIAL` run status) without crashing the batch.

\* \*\*Stateful Email Alerting \& Throttling:\*\* Sends styled HTML + plain-text emails via Gmail STARTTLS and tracks delivery state in `ops\_alert\_history` to prevent duplicate monthly reports and enforce a 7-day cooldown on service reminders.

\* \*\*Automated Operations \& Testing:\*\* Covered by 12 `pytest` unit tests and scheduled daily via Windows Task Scheduler (`scripts/run\_daily\_job.ps1`) with monthly rotating logs.



\## Project Structure



```text

dual-fuel-telematics/

|-- sql/                    # MySQL 8.0 DDL schema and analytical views

|-- src/

|   |-- config.py           # Environment \& credential loader (.env)

|   |-- validators.py       # Parsing, business rules, SHA-256 hashing

|   |-- db.py               # MySQL connector, idempotent inserts, audit queries

|   |-- sheets\_client.py    # Least-privilege Google Sheets API wrapper

|   |-- etl\_pipeline.py     # Main Extract -> Validate -> Load -> Sync orchestrator

|   |-- notifier.py         # HTML/plain-text email templates \& SMTP client

|   `-- alerts.py           # Monthly report \& 7-day throttled service engine

|-- scripts/

|   `-- run\_daily\_job.ps1   # Scheduled runner script with rotating logs

|-- tests/

|   `-- test\_pipeline.py    # Unit tests (pytest)

|-- .env.example            # Safe configuration template

|-- requirements.txt

`-- README.md

```



\## Quickstart



1\. \*\*Create and activate a virtual environment (Python 3.10+):\*\*

&#x20;  ```powershell

&#x20;  py -3 -m venv .venv

&#x20;  .\\.venv\\Scripts\\Activate.ps1

&#x20;  pip install -r requirements.txt

&#x20;  ```

2\. \*\*Configure environment variables:\*\*

&#x20;  Copy `.env.example` to `.env`, add your MySQL, Google Sheets, and Gmail App Password values, and place your Service Account JSON key at `secrets/google\_service\_account.json`.

3\. \*\*Initialize the database:\*\*

&#x20;  Execute the DDL and view scripts in `sql/` against your MySQL 8.0 instance.

4\. \*\*Run tests, ETL sync, and alerts:\*\*

&#x20;  ```powershell

&#x20;  python -m pytest -v

&#x20;  python -m src.etl\_pipeline

&#x20;  python -m src.alerts --dry-run

&#x20;  ```

