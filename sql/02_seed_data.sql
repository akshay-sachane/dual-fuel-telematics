-- ============================================================================
-- 02_seed_data.sql : Realistic Dummy Data (Nov–Dec 2026) for Testing
-- ============================================================================

USE vehicle_telematics;

-- 1. Register Vehicle (replace email with your actual email if you prefer)
INSERT IGNORE INTO dim_vehicles
    (vehicle_name, fuel_config, service_interval_km, service_interval_months, alert_lead_days, alert_lead_km, owner_email)
VALUES
    ('Tata Nexon Dark Edition PS CNG', 'CNG_PETROL', 7000, 6, 30, 1000, 'owner@example.com');

SET @vid = (SELECT vehicle_id FROM dim_vehicles WHERE vehicle_name = 'Tata Nexon Dark Edition PS CNG');

-- 2. Insert 3rd Servicing Record (at 13,000 km -> next due at 20,000 km or 2027-01-15)
INSERT IGNORE INTO fact_service_logs
    (vehicle_id, service_number, service_date, odometer_km, service_cost_inr, service_center, notes)
VALUES
    (@vid, 3, '2026-07-15', 13000, 4850.00, 'Tata Authorized Service - Pune', '3rd routine service completed');

-- 3. Insert 10 Fuel Refills across Nov & Dec 2026 (includes 1 partial CNG refill on Nov 20)
INSERT IGNORE INTO fact_fuel_logs
    (vehicle_id, refuel_date, fuel_type, amount_inr, fuel_qty, trip_km, total_odometer_km, is_full_tank, notes, source_row_hash)
VALUES
    (@vid, '2026-11-03', 'CNG',     820.00,  9.00, 162.00, 14120, 1, 'Full CNG tank',
        SHA2(CONCAT_WS('|', @vid, '2026-11-03', 'CNG', 820.00, 14120), 256)),
    (@vid, '2026-11-09', 'CNG',     780.00,  8.55, 158.00, 14278, 1, 'Full CNG tank',
        SHA2(CONCAT_WS('|', @vid, '2026-11-09', 'CNG', 780.00, 14278), 256)),
    (@vid, '2026-11-14', 'PETROL', 3650.00, 34.80, 470.00, 14748, 1, 'Full Petrol tank',
        SHA2(CONCAT_WS('|', @vid, '2026-11-14', 'PETROL', 3650.00, 14748), 256)),
    (@vid, '2026-11-20', 'CNG',     410.00,  4.50,  80.00, 14828, 0, 'Partial CNG top-up on highway',
        SHA2(CONCAT_WS('|', @vid, '2026-11-20', 'CNG', 410.00, 14828), 256)),
    (@vid, '2026-11-26', 'CNG',     540.00,  5.95, 112.00, 14940, 1, 'Full CNG tank - closes partial cycle',
        SHA2(CONCAT_WS('|', @vid, '2026-11-26', 'CNG', 540.00, 14940), 256)),
    (@vid, '2026-12-03', 'CNG',     840.00,  9.15, 170.00, 15110, 1, 'Full CNG tank',
        SHA2(CONCAT_WS('|', @vid, '2026-12-03', 'CNG', 840.00, 15110), 256)),
    (@vid, '2026-12-10', 'CNG',     790.00,  8.60, 155.00, 15265, 1, 'Full CNG tank',
        SHA2(CONCAT_WS('|', @vid, '2026-12-10', 'CNG', 790.00, 15265), 256)),
    (@vid, '2026-12-16', 'PETROL', 4000.00, 38.10, 525.00, 15790, 1, 'Full Petrol tank',
        SHA2(CONCAT_WS('|', @vid, '2026-12-16', 'PETROL', 4000.00, 15790), 256)),
    (@vid, '2026-12-22', 'CNG',     830.00,  9.05, 168.00, 15958, 1, 'Full CNG tank',
        SHA2(CONCAT_WS('|', @vid, '2026-12-22', 'CNG', 830.00, 15958), 256)),
    (@vid, '2026-12-28', 'CNG',     810.00,  8.80, 160.00, 16118, 1, 'Full CNG tank',
        SHA2(CONCAT_WS('|', @vid, '2026-12-28', 'CNG', 810.00, 16118), 256));