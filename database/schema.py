"""PostgreSQL DDL for RailScope."""

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS stations (
        station_code VARCHAR(10) PRIMARY KEY,
        station_name TEXT NOT NULL,
        city TEXT,
        state TEXT,
        railway_zone TEXT,
        latitude NUMERIC(9,6),
        longitude NUMERIC(9,6),
        station_type TEXT,
        data_source TEXT NOT NULL DEFAULT 'RailRadar API',
        retrieved_at TIMESTAMPTZ
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS trains (
        train_number VARCHAR(20) PRIMARY KEY,
        train_name TEXT NOT NULL,
        train_type TEXT,
        train_category TEXT,
        source_station_code VARCHAR(10) REFERENCES stations(station_code),
        source_station_name TEXT,
        destination_station_code VARCHAR(10) REFERENCES stations(station_code),
        destination_station_name TEXT,
        route_distance_km NUMERIC(10,2),
        route_distance_source TEXT,
        source_total_halts INTEGER,
        total_route_stations INTEGER,
        total_stops INTEGER,
        intermediate_stops INTEGER,
        average_distance_between_stops_km NUMERIC(10,2),
        avg_speed_kmph NUMERIC(8,2),
        run_days VARCHAR(80),
        data_source TEXT NOT NULL DEFAULT 'RailRadar API',
        retrieved_at TIMESTAMPTZ
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS train_routes (
        train_number VARCHAR(20) NOT NULL REFERENCES trains(train_number) ON DELETE CASCADE,
        station_code VARCHAR(10) NOT NULL REFERENCES stations(station_code),
        stop_sequence INTEGER NOT NULL CHECK (stop_sequence > 0),
        arrival_time TIME,
        departure_time TIME,
        arrival_day SMALLINT,
        departure_day SMALLINT,
        distance_from_origin_km NUMERIC(10,2),
        is_halt BOOLEAN,
        platform VARCHAR(30),
        data_source TEXT NOT NULL DEFAULT 'RailRadar API',
        retrieved_at TIMESTAMPTZ,
        PRIMARY KEY (train_number, stop_sequence)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_train_routes_station_code ON train_routes(station_code)",
    "CREATE INDEX IF NOT EXISTS idx_trains_category ON trains(train_category)",
    "CREATE INDEX IF NOT EXISTS idx_stations_state ON stations(state)",
]
