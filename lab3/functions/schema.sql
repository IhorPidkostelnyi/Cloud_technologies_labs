CREATE TABLE IF NOT EXISTS measurements (
    sensor_id varchar(64) NOT NULL,
    measured_at timestamptz NOT NULL,
    sensor_type text NOT NULL CHECK (sensor_type IN ('temperature', 'humidity', 'light')),
    value double precision NOT NULL,
    unit text NOT NULL,
    latitude double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    anomaly boolean NOT NULL,
    raw jsonb NOT NULL,
    PRIMARY KEY (sensor_id, measured_at)
);
