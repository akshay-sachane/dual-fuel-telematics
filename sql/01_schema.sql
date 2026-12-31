-- ============================================================================
-- 01_schema.sql : Dual-Fuel Vehicle Telematics & Predictive Maintenance (3NF)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS vehicle_telematics;
USE vehicle_telematics;

-- 1. Vehicle Dimension Table (supports multiple vehicles cleanly)
CREATE TABLE IF NOT EXISTS dim_vehicles (
    vehicle_id              INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_name            VARCHAR(100) NOT NULL UNIQUE,
    fuel_config             ENUM('CNG_PETROL', 'PETROL', 'DIESEL', 'EV') NOT NULL DEFAULT 'CNG_PETROL',
    service_interval_km     INT NOT NULL DEFAULT 7000,
    service_interval_months INT NOT NULL DEFAULT 6,
    alert_lead_days         INT NOT NULL DEFAULT 30,
    alert_lead_km           INT NOT NULL DEFAULT 1000,
    owner_email             VARCHAR(150) NOT NULL,
    created_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Fuel Refill Fact Table
CREATE TABLE IF NOT EXISTS fact_fuel_logs (
    log_id             INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_id         INT NOT NULL,
    refuel_date        DATE NOT NULL,
    fuel_type          ENUM('CNG', 'PETROL') NOT NULL,
    amount_inr         DECIMAL(10, 2) NOT NULL CHECK (amount_inr > 0),
    fuel_qty           DECIMAL(8, 2)  NOT NULL CHECK (fuel_qty > 0),   -- kg for CNG, liters for Petrol
    unit_price_inr     DECIMAL(8, 2)  GENERATED ALWAYS AS (
                           CASE WHEN fuel_qty > 0 THEN ROUND(amount_inr / fuel_qty, 2) ELSE NULL END
                       ) STORED,
    trip_km            DECIMAL(8, 2)  NOT NULL DEFAULT 0 CHECK (trip_km >= 0), -- 0 = baseline reset row
    total_odometer_km  INT            NOT NULL CHECK (total_odometer_km > 0),
    is_full_tank       TINYINT        NOT NULL DEFAULT 1,              -- 1 = Full Tank, 0 = Partial Top-Up
    notes              VARCHAR(255)   NULL,
    source_row_hash    CHAR(64)       NOT NULL,                        -- SHA-256 hash for idempotent ETL upserts
    ingested_at        TIMESTAMP      DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_fuel_vehicle FOREIGN KEY (vehicle_id) REFERENCES dim_vehicles(vehicle_id),
    CONSTRAINT uq_fuel_row_hash UNIQUE (source_row_hash),
    INDEX idx_fuel_vehicle_type_date (vehicle_id, fuel_type, refuel_date)
);

-- 3. Servicing History Fact Table
CREATE TABLE IF NOT EXISTS fact_service_logs (
    service_id       INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_id       INT NOT NULL,
    service_number   INT NOT NULL,
    service_date     DATE NOT NULL,
    odometer_km      INT NOT NULL CHECK (odometer_km > 0),
    service_cost_inr DECIMAL(10, 2) DEFAULT 0.00,
    service_center   VARCHAR(150) NULL,
    notes            VARCHAR(255) NULL,
    ingested_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_service_vehicle FOREIGN KEY (vehicle_id) REFERENCES dim_vehicles(vehicle_id),
    CONSTRAINT uq_vehicle_service_num UNIQUE (vehicle_id, service_number)
);

-- 4. Stateful Alert Audit Table (prevents duplicate daily/weekly alert spam)
CREATE TABLE IF NOT EXISTS ops_alert_history (
    alert_id     INT AUTO_INCREMENT PRIMARY KEY,
    vehicle_id   INT NOT NULL,
    alert_type   ENUM('MONTHLY_SUMMARY', 'SERVICE_REMINDER') NOT NULL,
    cycle_key    VARCHAR(50) NOT NULL,   -- e.g., '2026-12' for monthly, 'SVC-4' for 4th service
    sent_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status       ENUM('SENT', 'FAILED') NOT NULL DEFAULT 'SENT',
    details      VARCHAR(255) NULL,

    CONSTRAINT fk_alert_vehicle FOREIGN KEY (vehicle_id) REFERENCES dim_vehicles(vehicle_id),
    INDEX idx_alert_lookup (vehicle_id, alert_type, cycle_key, sent_at)
);

-- 5. Pipeline Observability Table (logs every Python ETL run)
CREATE TABLE IF NOT EXISTS ops_pipeline_runs (
    run_id        INT AUTO_INCREMENT PRIMARY KEY,
    started_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at   TIMESTAMP NULL,
    rows_ingested INT NOT NULL DEFAULT 0,
    rows_skipped  INT NOT NULL DEFAULT 0,
    rows_rejected INT NOT NULL DEFAULT 0,
    status        ENUM('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED') NOT NULL DEFAULT 'RUNNING',
    error_message TEXT NULL
);