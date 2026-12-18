
CREATE TABLE IF NOT EXISTS ais_positions (
    mmsi VARCHAR(9) NOT NULL,
    base_date_time TIMESTAMPTZ NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    sog DOUBLE PRECISION,
    status SMALLINT,
    vessel_name TEXT,

    PRIMARY KEY (mmsi, base_date_time)
);

CREATE INDEX IF NOT EXISTS ais_positions_date_idx
    ON ais_positions (base_date_time);

CREATE TABLE IF NOT EXISTS vessel_statistics (
    dataset_date DATE NOT NULL,
    mmsi VARCHAR(9) NOT NULL,
    vessel_name TEXT,
    point_count BIGINT NOT NULL,
    moored_seconds BIGINT NOT NULL,
    moving_seconds BIGINT NOT NULL,
    anchored_seconds BIGINT NOT NULL,
    unknown_seconds BIGINT NOT NULL,
    observed_seconds BIGINT NOT NULL,
    distance_nm DOUBLE PRECISION NOT NULL,
    distance_km DOUBLE PRECISION NOT NULL,
    excluded_gap_seconds BIGINT NOT NULL,
    rejected_segments BIGINT NOT NULL,
    PRIMARY KEY (dataset_date, mmsi)
);

CREATE TABLE IF NOT EXISTS data_quality (
    dataset_date DATE PRIMARY KEY,
    total_rows BIGINT NOT NULL,
    invalid_core_rows BIGINT NOT NULL,
    duplicate_key_rows BIGINT NOT NULL,
    valid_rows BIGINT NOT NULL,
    valid_percentage DOUBLE PRECISION NOT NULL,
    unique_vessels INTEGER NOT NULL,
    missing_sog BIGINT NOT NULL,
    missing_status BIGINT NOT NULL
);
