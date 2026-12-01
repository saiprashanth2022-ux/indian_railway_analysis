"""Idempotent PostgreSQL loading with natural-key upserts."""
from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from database.schema import SCHEMA_STATEMENTS


STATION_INSERT = text("""
    INSERT INTO stations (
        station_code, station_name, city, state, railway_zone, latitude,
        longitude, station_type, data_source, retrieved_at
    ) VALUES (
        :station_code, :station_name, :city, :state, :railway_zone, :latitude,
        :longitude, :station_type, :data_source, :retrieved_at
    )
    ON CONFLICT (station_code) DO UPDATE SET
        station_name = EXCLUDED.station_name,
        city = COALESCE(EXCLUDED.city, stations.city),
        state = COALESCE(EXCLUDED.state, stations.state),
        railway_zone = COALESCE(EXCLUDED.railway_zone, stations.railway_zone),
        latitude = COALESCE(EXCLUDED.latitude, stations.latitude),
        longitude = COALESCE(EXCLUDED.longitude, stations.longitude),
        station_type = COALESCE(EXCLUDED.station_type, stations.station_type),
        data_source = EXCLUDED.data_source,
        retrieved_at = EXCLUDED.retrieved_at
""")

TRAIN_INSERT = text("""
    INSERT INTO trains (
        train_number, train_name, train_type, train_category, source_station_code,
        source_station_name, destination_station_code, destination_station_name,
        route_distance_km, route_distance_source, source_total_halts,
        total_route_stations, total_stops, intermediate_stops,
        average_distance_between_stops_km, avg_speed_kmph, run_days,
        data_source, retrieved_at
    ) VALUES (
        :train_number, :train_name, :train_type, :train_category, :source_station_code,
        :source_station_name, :destination_station_code, :destination_station_name,
        :route_distance_km, :route_distance_source, :source_total_halts,
        :total_route_stations, :total_stops, :intermediate_stops,
        :average_distance_between_stops_km, :avg_speed_kmph, :run_days,
        :data_source, :retrieved_at
    )
    ON CONFLICT (train_number) DO UPDATE SET
        train_name = EXCLUDED.train_name,
        train_type = EXCLUDED.train_type,
        train_category = EXCLUDED.train_category,
        source_station_code = EXCLUDED.source_station_code,
        source_station_name = EXCLUDED.source_station_name,
        destination_station_code = EXCLUDED.destination_station_code,
        destination_station_name = EXCLUDED.destination_station_name,
        route_distance_km = EXCLUDED.route_distance_km,
        route_distance_source = EXCLUDED.route_distance_source,
        source_total_halts = EXCLUDED.source_total_halts,
        total_route_stations = EXCLUDED.total_route_stations,
        total_stops = EXCLUDED.total_stops,
        intermediate_stops = EXCLUDED.intermediate_stops,
        average_distance_between_stops_km = EXCLUDED.average_distance_between_stops_km,
        avg_speed_kmph = EXCLUDED.avg_speed_kmph,
        run_days = EXCLUDED.run_days,
        data_source = EXCLUDED.data_source,
        retrieved_at = EXCLUDED.retrieved_at
""")

INTEGER_COLUMNS = {
    "source_total_halts", "total_route_stations", "total_stops", "intermediate_stops",
    "stop_sequence", "arrival_day", "departure_day", "trains_serving_station",
    "unique_connected_stations", "connectivity_rank",
}


ROUTE_INSERT = text("""
    INSERT INTO train_routes (
        train_number, station_code, stop_sequence, arrival_time, departure_time,
        arrival_day, departure_day, distance_from_origin_km, is_halt, platform,
        data_source, retrieved_at
    ) VALUES (
        :train_number, :station_code, :stop_sequence, :arrival_time, :departure_time,
        :arrival_day, :departure_day, :distance_from_origin_km, :is_halt, :platform,
        :data_source, :retrieved_at
    )
    ON CONFLICT (train_number, stop_sequence) DO UPDATE SET
        station_code = EXCLUDED.station_code,
        arrival_time = EXCLUDED.arrival_time,
        departure_time = EXCLUDED.departure_time,
        arrival_day = EXCLUDED.arrival_day,
        departure_day = EXCLUDED.departure_day,
        distance_from_origin_km = EXCLUDED.distance_from_origin_km,
        is_halt = EXCLUDED.is_halt,
        platform = EXCLUDED.platform,
        data_source = EXCLUDED.data_source,
        retrieved_at = EXCLUDED.retrieved_at
""")


def _python_value(value: Any) -> Any:
    if value is None:
        return None
    try:
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and missing:
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (datetime,)):
        return value
    return value


def dataframe_records(frame: pd.DataFrame, columns: list[str]) -> list[dict[str, Any]]:
    """Convert selected DataFrame columns to SQLAlchemy-ready Python records."""
    if frame.empty:
        return []
    records: list[dict[str, Any]] = []
    for row in frame.to_dict(orient="records"):
        record: dict[str, Any] = {}
        for column in columns:
            value = _python_value(row.get(column))
            # pandas represents nullable integer columns as floats (for example
            # 2.0). Convert these back to Python ints for PostgreSQL INTEGER and
            # SMALLINT fields after the cleaning layer has validated them.
            if column in INTEGER_COLUMNS and value is not None:
                numeric = float(value)
                if numeric.is_integer():
                    value = int(numeric)
            record[column] = value
        records.append(record)
    return records


def create_tables(engine: Engine) -> None:
    with engine.begin() as connection:
        for statement in SCHEMA_STATEMENTS:
            connection.exec_driver_sql(statement)


def load_data(
    engine: Engine,
    trains: pd.DataFrame,
    stations: pd.DataFrame,
    routes: pd.DataFrame,
) -> dict[str, int]:
    """Create tables and upsert stations, trains, then route stops in FK order."""
    create_tables(engine)

    station_columns = ["station_code", "station_name", "city", "state", "railway_zone", "latitude", "longitude", "station_type", "data_source", "retrieved_at"]
    train_columns = ["train_number", "train_name", "train_type", "train_category", "source_station_code", "source_station_name", "destination_station_code", "destination_station_name", "route_distance_km", "route_distance_source", "source_total_halts", "total_route_stations", "total_stops", "intermediate_stops", "average_distance_between_stops_km", "avg_speed_kmph", "run_days", "data_source", "retrieved_at"]
    route_columns = ["train_number", "station_code", "stop_sequence", "arrival_time", "departure_time", "arrival_day", "departure_day", "distance_from_origin_km", "is_halt", "platform", "data_source", "retrieved_at"]

    station_records = dataframe_records(stations, station_columns)
    train_records = dataframe_records(trains, train_columns)
    route_records = dataframe_records(routes, route_columns)
    with engine.begin() as connection:
        if station_records:
            connection.execute(STATION_INSERT, station_records)
        if train_records:
            connection.execute(TRAIN_INSERT, train_records)
        if route_records:
            connection.execute(ROUTE_INSERT, route_records)
    return {"stations_upserted": len(station_records), "trains_upserted": len(train_records), "route_stops_upserted": len(route_records)}
