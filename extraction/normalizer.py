"""Convert raw RailRadar JSON envelopes into relational, uncleaned rows."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

from config import ROUTE_COLUMNS, STATION_COLUMNS, TRAIN_COLUMNS


def _obj(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def normalize_railradar_bundle(bundle: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Flatten provider JSON; values are copied, not inferred or fabricated."""
    retrieved_at = bundle.get("retrieved_at_utc") or datetime.now(timezone.utc).isoformat()
    train_rows: list[dict[str, Any]] = []
    station_by_code: dict[str, dict[str, Any]] = {}
    route_rows: list[dict[str, Any]] = []

    def add_station(raw: dict[str, Any] | None, city: Any = None, state: Any = None,
                    zone: Any = None, station_type: Any = None) -> None:
        station = _obj(raw)
        code = str(station.get("code") or "").strip().upper()
        if not code:
            return
        existing = station_by_code.get(code, {})
        candidate = {
            "station_code": code,
            "station_name": station.get("name") or existing.get("station_name"),
            "city": city or existing.get("city"),
            "state": state or existing.get("state"),
            "railway_zone": zone or existing.get("railway_zone"),
            "latitude": station.get("lat", existing.get("latitude")),
            "longitude": station.get("lng", existing.get("longitude")),
            "station_type": station_type or existing.get("station_type"),
            "data_source": "RailRadar API",
            "retrieved_at": retrieved_at,
        }
        # Keep the first non-empty source value for each station attribute.
        for key, value in candidate.items():
            if value not in (None, "") and existing.get(key) in (None, ""):
                existing[key] = value
        existing.setdefault("station_code", code)
        existing.setdefault("data_source", "RailRadar API")
        existing.setdefault("retrieved_at", retrieved_at)
        station_by_code[code] = existing

    # Station board responses include a useful station-level metadata object.
    for response in (bundle.get("station_boards") or {}).values():
        data = _obj(_obj(response).get("data"))
        station = _obj(data.get("station"))
        add_station(
            station,
            city=station.get("city"),
            state=station.get("state"),
            zone=station.get("railwayZone") or station.get("zone"),
            station_type=station.get("stationType"),
        )

    # Full timetable responses are the main source for train and stop records.
    for requested_number, response in (bundle.get("train_schedules") or {}).items():
        data = _obj(_obj(response).get("data"))
        train = _obj(data.get("train"))
        number = str(train.get("number") or requested_number or "").strip()
        source = _obj(train.get("source"))
        destination = _obj(train.get("destination"))
        add_station(source)
        add_station(destination)

        train_rows.append({
            "train_number": number,
            "train_name": train.get("name"),
            "train_type": train.get("type"),
            "train_category": train.get("category"),
            "source_station_code": source.get("code"),
            "source_station_name": source.get("name"),
            "destination_station_code": destination.get("code"),
            "destination_station_name": destination.get("name"),
            "route_distance_km_source": train.get("distance"),
            "source_total_halts": train.get("totalHalts"),
            "avg_speed_kmph": train.get("avgSpeed"),
            "run_days": ",".join(train.get("runDays") or []) if isinstance(train.get("runDays"), list) else train.get("runDays"),
            "data_source": "RailRadar API",
            "retrieved_at": retrieved_at,
        })

        route = data.get("route") or []
        if not isinstance(route, list):
            continue
        for stop in route:
            stop = _obj(stop)
            station = _obj(stop.get("station"))
            add_station(station)
            route_rows.append({
                "train_number": number,
                "station_code": station.get("code"),
                "station_name": station.get("name"),
                "stop_sequence": stop.get("sequence"),
                "arrival_time": stop.get("arrival"),
                "departure_time": stop.get("departure"),
                "arrival_day": stop.get("arrivalDay"),
                "departure_day": stop.get("departureDay"),
                "distance_from_origin_km": stop.get("distance"),
                "is_halt": stop.get("isHalt"),
                "platform": stop.get("platform"),
                "data_source": "RailRadar API",
                "retrieved_at": retrieved_at,
            })

    # Preserve station metadata for selected hub stations even if their schedule is empty.
    trains_df = pd.DataFrame(train_rows, columns=TRAIN_COLUMNS)
    stations_df = pd.DataFrame(list(station_by_code.values()), columns=STATION_COLUMNS)
    routes_df = pd.DataFrame(route_rows, columns=ROUTE_COLUMNS)
    return trains_df, stations_df, routes_df
