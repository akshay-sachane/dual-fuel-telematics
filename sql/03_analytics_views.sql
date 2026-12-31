-- ============================================================================
-- 03_analytics_views.sql : Analytical Views (CTEs & Window Functions)
-- ============================================================================

USE vehicle_telematics;

-- VIEW 1: Tank-Level Enriched Fuel Metrics (Handles Partial + Baseline Rows)
CREATE OR REPLACE VIEW vw_fuel_enriched AS
WITH cycle_assigned AS (
    SELECT
        f.log_id,
        f.vehicle_id,
        v.vehicle_name,
        f.refuel_date,
        f.fuel_type,
        f.amount_inr,
        f.fuel_qty,
        f.unit_price_inr,
        f.trip_km,
        f.total_odometer_km,
        f.is_full_tank,
        COALESCE(
            SUM(CASE WHEN f.is_full_tank = 1 THEN 1 ELSE 0 END) OVER (
                PARTITION BY f.vehicle_id, f.fuel_type
                ORDER BY f.refuel_date, f.log_id
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ),
            0
        ) AS tank_cycle_id
    FROM fact_fuel_logs f
    JOIN dim_vehicles v ON f.vehicle_id = v.vehicle_id
),
cycle_totals AS (
    SELECT
        *,
        SUM(trip_km)    OVER (PARTITION BY vehicle_id, fuel_type, tank_cycle_id) AS cycle_km,
        SUM(fuel_qty)   OVER (PARTITION BY vehicle_id, fuel_type, tank_cycle_id) AS cycle_qty,
        SUM(amount_inr) OVER (PARTITION BY vehicle_id, fuel_type, tank_cycle_id) AS cycle_amount_inr
    FROM cycle_assigned
)
SELECT
    log_id,
    vehicle_id,
    vehicle_name,
    refuel_date,
    fuel_type,
    amount_inr,
    fuel_qty,
    unit_price_inr,
    trip_km,
    total_odometer_km,
    is_full_tank,
    CASE
        WHEN is_full_tank = 1 AND cycle_km > 0 AND cycle_qty > 0
        THEN ROUND(cycle_km / cycle_qty, 2)
        ELSE NULL
    END AS tank_mileage_km_per_unit,
    CASE
        WHEN is_full_tank = 1 AND cycle_km > 0
        THEN ROUND(cycle_amount_inr / cycle_km, 2)
        ELSE NULL
    END AS tank_cost_per_km_inr,
    ROUND(
        SUM(amount_inr) OVER (
            PARTITION BY vehicle_id, fuel_type
            ORDER BY refuel_date, log_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ), 2
    ) AS cumulative_fuel_spend_inr,
    ROUND(
        SUM(amount_inr) OVER (
            PARTITION BY vehicle_id
            ORDER BY refuel_date, log_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ), 2
    ) AS cumulative_total_spend_inr
FROM cycle_totals;

-- VIEW 2: Monthly KPI Summary (Total Spend = All Rows; Mileage/Rs-per-km = trip_km > 0)
CREATE OR REPLACE VIEW vw_monthly_kpi_summary AS
WITH lifetime_petrol_rate AS (
    SELECT
        vehicle_id,
        SUM(CASE WHEN fuel_type = 'PETROL' AND trip_km > 0 THEN amount_inr ELSE 0 END)
            / NULLIF(SUM(CASE WHEN fuel_type = 'PETROL' AND trip_km > 0 THEN trip_km ELSE 0 END), 0) AS lifetime_petrol_cost_per_km
    FROM fact_fuel_logs
    GROUP BY vehicle_id
),
monthly_agg AS (
    SELECT
        f.vehicle_id,
        v.vehicle_name,
        DATE_FORMAT(f.refuel_date, '%Y-%m') AS billing_month,
        COUNT(*) AS refill_count,
        ROUND(SUM(f.amount_inr), 2) AS total_spend_inr,
        ROUND(SUM(CASE WHEN f.fuel_type = 'CNG'    THEN f.amount_inr ELSE 0 END), 2) AS cng_spend_inr,
        ROUND(SUM(CASE WHEN f.fuel_type = 'PETROL' THEN f.amount_inr ELSE 0 END), 2) AS petrol_spend_inr,
        ROUND(SUM(CASE WHEN f.fuel_type = 'CNG'    AND f.trip_km > 0 THEN f.amount_inr ELSE 0 END), 2) AS meas_cng_spend_inr,
        ROUND(SUM(CASE WHEN f.fuel_type = 'PETROL' AND f.trip_km > 0 THEN f.amount_inr ELSE 0 END), 2) AS meas_petrol_spend_inr,
        ROUND(SUM(CASE WHEN f.trip_km > 0          THEN f.amount_inr ELSE 0 END), 2) AS meas_total_spend_inr,
        ROUND(SUM(CASE WHEN f.fuel_type = 'CNG'    AND f.trip_km > 0 THEN f.trip_km    ELSE 0 END), 2) AS cng_km,
        ROUND(SUM(CASE WHEN f.fuel_type = 'PETROL' AND f.trip_km > 0 THEN f.trip_km    ELSE 0 END), 2) AS petrol_km,
        ROUND(SUM(CASE WHEN f.trip_km > 0          THEN f.trip_km    ELSE 0 END), 2) AS total_km,
        ROUND(SUM(CASE WHEN f.fuel_type = 'CNG'    AND f.trip_km > 0 THEN f.fuel_qty   ELSE 0 END), 2) AS cng_kg,
        ROUND(SUM(CASE WHEN f.fuel_type = 'PETROL' AND f.trip_km > 0 THEN f.fuel_qty   ELSE 0 END), 2) AS petrol_ltr
    FROM fact_fuel_logs f
    JOIN dim_vehicles v ON f.vehicle_id = v.vehicle_id
    GROUP BY f.vehicle_id, v.vehicle_name, DATE_FORMAT(f.refuel_date, '%Y-%m')
)
SELECT
    m.vehicle_id,
    m.vehicle_name,
    m.billing_month,
    m.refill_count,
    m.total_spend_inr,
    m.cng_spend_inr,
    m.petrol_spend_inr,
    m.cng_km,
    m.petrol_km,
    m.total_km,
    ROUND(m.cng_km / NULLIF(m.cng_kg, 0), 2)                      AS avg_cng_km_per_kg,
    ROUND(m.petrol_km / NULLIF(m.petrol_ltr, 0), 2)               AS avg_petrol_km_per_ltr,
    ROUND(m.meas_cng_spend_inr / NULLIF(m.cng_km, 0), 2)          AS cng_cost_per_km_inr,
    ROUND(m.meas_petrol_spend_inr / NULLIF(m.petrol_km, 0), 2)    AS petrol_cost_per_km_inr,
    ROUND(m.meas_total_spend_inr / NULLIF(m.total_km, 0), 2)      AS blended_cost_per_km_inr,
    ROUND(
        (m.cng_km * COALESCE(m.meas_petrol_spend_inr / NULLIF(m.petrol_km, 0), lp.lifetime_petrol_cost_per_km))
        - m.meas_cng_spend_inr,
        2
    ) AS est_cng_savings_inr
FROM monthly_agg m
LEFT JOIN lifetime_petrol_rate lp ON m.vehicle_id = lp.vehicle_id;

-- VIEW 3: Predictive Service Countdown (UNCHANGED — 7,000 km OR 6 Months)
CREATE OR REPLACE VIEW vw_service_due_status AS
WITH latest_service AS (
    SELECT
        service_id,
        vehicle_id,
        service_number,
        service_date,
        odometer_km,
        ROW_NUMBER() OVER (
            PARTITION BY vehicle_id
            ORDER BY service_date DESC, service_id DESC
        ) AS rn
    FROM fact_service_logs
),
latest_fuel_odo AS (
    SELECT
        vehicle_id,
        MAX(total_odometer_km) AS max_fuel_odometer_km
    FROM fact_fuel_logs
    GROUP BY vehicle_id
),
calc AS (
    SELECT
        v.vehicle_id,
        v.vehicle_name,
        v.owner_email,
        ls.service_number AS last_service_number,
        ls.service_date   AS last_service_date,
        ls.odometer_km    AS last_service_odometer_km,
        GREATEST(COALESCE(lf.max_fuel_odometer_km, 0), COALESCE(ls.odometer_km, 0)) AS current_odometer_km,
        ls.service_number + 1 AS next_service_number,
        ls.odometer_km + v.service_interval_km AS next_due_odometer_km,
        DATE_ADD(ls.service_date, INTERVAL v.service_interval_months MONTH) AS next_due_date,
        (ls.odometer_km + v.service_interval_km)
            - GREATEST(COALESCE(lf.max_fuel_odometer_km, 0), COALESCE(ls.odometer_km, 0)) AS km_remaining,
        DATEDIFF(
            DATE_ADD(ls.service_date, INTERVAL v.service_interval_months MONTH),
            CURDATE()
        ) AS days_remaining,
        v.alert_lead_days,
        v.alert_lead_km
    FROM dim_vehicles v
    JOIN latest_service ls ON v.vehicle_id = ls.vehicle_id AND ls.rn = 1
    LEFT JOIN latest_fuel_odo lf ON v.vehicle_id = lf.vehicle_id
)
SELECT
    vehicle_id,
    vehicle_name,
    owner_email,
    last_service_number,
    last_service_date,
    last_service_odometer_km,
    current_odometer_km,
    next_service_number,
    next_due_odometer_km,
    next_due_date,
    km_remaining,
    days_remaining,
    CASE
        WHEN days_remaining <= 0 OR km_remaining <= 0 THEN 'OVERDUE'
        WHEN days_remaining <= alert_lead_days AND km_remaining <= alert_lead_km THEN 'BOTH_DUE_SOON'
        WHEN days_remaining <= alert_lead_days THEN 'DATE_DUE_SOON'
        WHEN km_remaining <= alert_lead_km THEN 'KM_DUE_SOON'
        ELSE 'OK'
    END AS service_status,
    CASE
        WHEN days_remaining <= alert_lead_days OR km_remaining <= alert_lead_km THEN 1
        ELSE 0
    END AS should_trigger_alert
FROM calc;