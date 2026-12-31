-- Geolokacija IP adrese (ADR 0059): jednom po IP-u, puno domena
-- dijeli isti poslužitelj/IP pa se lon/lat ne ponavljaju po domeni.
-- Izvor: DB-IP City Lite (CC BY 4.0), lokalna .mmdb datoteka.
CREATE TABLE IF NOT EXISTS ip_geolocation (
    ip_address   INET PRIMARY KEY,
    latitude     NUMERIC(8,5),
    longitude    NUMERIC(8,5),
    country_code CHAR(2),
    country_name VARCHAR(100),
    city_name    VARCHAR(150),
    time_zone    VARCHAR(64),
    source       VARCHAR(100) NOT NULL DEFAULT 'DB-IP City Lite',
    checked_at   TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_ip_geolocation_coords
    ON ip_geolocation (latitude, longitude)
    WHERE latitude IS NOT NULL AND longitude IS NOT NULL;
