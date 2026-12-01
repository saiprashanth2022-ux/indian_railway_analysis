"""Cleaning and type standardisation for the RailScope relational dataset."""
from __future__ import annotations

import re
from datetime import datetime, time
from typing import Any

import numpy as np
import pandas as pd

from config import ROUTE_COLUMNS, STATION_COLUMNS, TRAIN_COLUMNS

TRAIN_NUMBER_RE = re.compile(r"^[A-Z0-9][A-Z0-9 /_-]{0,19}$")
STATION_CODE_RE = re.compile(r"^[A-Z0-9]{1,10}$")


def _ensure_columns(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    result = frame.copy() if frame is not None else pd.DataFrame()
    for column in columns:
        if column not in result.columns:
            result[column] = None
    return result[columns].copy()


def _clean_text(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and np.isnan(value)) or pd.isna(value):
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def _to_float(value: Any) -> float | None:
    if value is None or _clean_text(value) is None:
        return None
    try:
        number = float(value)
        return number if np.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    number = _to_float(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def _parse_time(value: Any) -> tuple[time | None, bool]:
    """Return (time, invalid_nonblank_value). Blank times are valid for endpoints."""
    text = _clean_text(value)
    if text is None:
        return None, False
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time(), False
        except ValueError:
            pass
    return None, True


def _parse_bool(value: Any) -> bool | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return None


def clean_dataframes(
    trains: pd.DataFrame,
    stations: pd.DataFrame,
    routes: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Clean three source frames and return valid frames, rejects, duplicates, summary."""
    trains = _ensure_columns(trains, TRAIN_COLUMNS)
    stations = _ensure_columns(stations, STATION_COLUMNS)
    routes = _ensure_columns(routes, ROUTE_COLUMNS)
    rejected_rows: list[dict[str, Any]] = []
    duplicate_frames: list[pd.DataFrame] = []

    extracted_counts = {
        "trains": int(len(trains)),
        "stations": int(len(stations)),
        "route_stops": int(len(routes)),
    }

    # Train master: identifiers are stored as text because train identifiers may include letters.
    trains["train_number"] = trains["train_number"].map(lambda v: (_clean_text(v) or "").upper())
    for column in ["train_name", "train_type", "train_category", "source_station_code",
                   "source_station_name", "destination_station_code", "destination_station_name",
                   "run_days", "data_source", "retrieved_at"]:
        trains[column] = trains[column].map(_clean_text)
    for column in ["source_station_code", "destination_station_code"]:
        trains[column] = trains[column].str.upper()

    invalid_train_indices = []
    for idx, row in trains.iterrows():
        reasons = []
        if not TRAIN_NUMBER_RE.fullmatch(row["train_number"] or ""):
            reasons.append("invalid_train_number")
        if not row["train_name"]:
            reasons.append("missing_train_name")
        if reasons:
            invalid_train_indices.append(idx)
            rejected_rows.append({"record_type": "train", "source_index": idx,
                                  "reason": ";".join(reasons), **row.to_dict()})

    trains = trains.drop(index=invalid_train_indices).copy()
    if not trains.empty:
        dup_mask = trains.duplicated(subset=["train_number"], keep="first")
        if dup_mask.any():
            duplicate_frames.append(trains.loc[dup_mask].assign(record_type="train", duplicate_key="train_number"))
            trains = trains.loc[~dup_mask].copy()

    for column in ["route_distance_km_source", "source_total_halts", "avg_speed_kmph"]:
        trains[column] = trains[column].map(_to_float)
    trains["source_total_halts"] = trains["source_total_halts"].map(
        lambda value: int(value) if value is not None and value >= 0 else None
    )
    # Negative source distances/speeds are impossible in this context. Treat
    # them as invalid optional source fields (NULL), rather than deriving metrics
    # from them or rejecting an otherwise usable train record.
    for column in ["route_distance_km_source", "avg_speed_kmph"]:
        trains[column] = trains[column].map(
            lambda value: value if value is not None and value >= 0 else None
        )

    # Ensure train origins and destinations also exist in the station dimension.
    # Some CSV sources list endpoints in the train master but omit them from route rows.
    endpoint_rows = []
    # Normalize station codes before matching endpoint metadata. If the station
    # exists but its name is blank, fill it from the train's source/destination
    # fields instead of later rejecting a station that already has a valid code.
    if "station_code" not in stations.columns:
        stations["station_code"] = None
    stations["station_code"] = stations["station_code"].map(
        lambda value: (_clean_text(value) or "").upper()
    )
    known_station_codes = set(stations["station_code"].dropna().astype(str))
    for _, train_row in trains.iterrows():
        for code_field, name_field in (("source_station_code", "source_station_name"),
                                       ("destination_station_code", "destination_station_name")):
            endpoint_code = _clean_text(train_row.get(code_field))
            endpoint_name = _clean_text(train_row.get(name_field))
            if not endpoint_code or not endpoint_name:
                continue
            endpoint_code = endpoint_code.upper()
            matching = stations.index[stations["station_code"] == endpoint_code].tolist()
            if matching:
                for station_index in matching:
                    if _clean_text(stations.at[station_index, "station_name"] if "station_name" in stations.columns else None) is None:
                        stations.at[station_index, "station_name"] = endpoint_name
            elif endpoint_code not in known_station_codes:
                endpoint_rows.append({
                    "station_code": endpoint_code,
                    "station_name": endpoint_name,
                    "data_source": train_row.get("data_source") or "Source dataset",
                    "retrieved_at": train_row.get("retrieved_at"),
                })
                known_station_codes.add(endpoint_code)
    if endpoint_rows:
        stations = pd.concat([stations, pd.DataFrame(endpoint_rows)], ignore_index=True, sort=False)
    stations = _ensure_columns(stations, STATION_COLUMNS)

    # Station dimension. Station code is the stable natural key in the API response.
    stations["station_code"] = stations["station_code"].map(lambda v: (_clean_text(v) or "").upper())
    for column in ["station_name", "city", "state", "railway_zone", "station_type", "data_source", "retrieved_at"]:
        stations[column] = stations[column].map(_clean_text)
    for column in ["latitude", "longitude"]:
        stations[column] = stations[column].map(_to_float)

    invalid_station_indices = []
    for idx, row in stations.iterrows():
        reasons = []
        if not STATION_CODE_RE.fullmatch(row["station_code"] or ""):
            reasons.append("invalid_or_missing_station_code")
        if not row["station_name"]:
            reasons.append("missing_station_name")
        if row["latitude"] is not None and not (-90 <= row["latitude"] <= 90):
            stations.at[idx, "latitude"] = None
        if row["longitude"] is not None and not (-180 <= row["longitude"] <= 180):
            stations.at[idx, "longitude"] = None
        if reasons:
            invalid_station_indices.append(idx)
            rejected_rows.append({"record_type": "station", "source_index": idx,
                                  "reason": ";".join(reasons), **row.to_dict()})
    stations = stations.drop(index=invalid_station_indices).copy()
    if not stations.empty:
        dup_mask = stations.duplicated(subset=["station_code"], keep="first")
        if dup_mask.any():
            duplicate_frames.append(stations.loc[dup_mask].assign(record_type="station", duplicate_key="station_code"))
            stations = stations.loc[~dup_mask].copy()

    # Train-stop records: allow missing endpoint arrival/departure values, but reject malformed times.
    routes["train_number"] = routes["train_number"].map(lambda v: (_clean_text(v) or "").upper())
    routes["station_code"] = routes["station_code"].map(lambda v: (_clean_text(v) or "").upper())
    routes["station_name"] = routes["station_name"].map(_clean_text)
    for column in ["platform", "data_source", "retrieved_at"]:
        routes[column] = routes[column].map(_clean_text)

    valid_train_numbers = set(trains["train_number"].tolist())
    valid_station_codes = set(stations["station_code"].tolist())
    station_names_by_code = dict(zip(stations["station_code"], stations["station_name"]))
    cleaned_route_rows: list[dict[str, Any]] = []
    route_duplicates: list[dict[str, Any]] = []
    seen_route_keys: set[tuple[str, int]] = set()

    for idx, row in routes.iterrows():
        record = row.to_dict()
        reasons: list[str] = []
        train_number = record.get("train_number") or ""
        station_code = record.get("station_code") or ""
        if not record.get("station_name") and station_code in station_names_by_code:
            record["station_name"] = station_names_by_code[station_code]
        if not TRAIN_NUMBER_RE.fullmatch(train_number):
            reasons.append("invalid_train_number")
        elif train_number not in valid_train_numbers:
            reasons.append("train_master_record_missing")
        if not STATION_CODE_RE.fullmatch(station_code):
            reasons.append("invalid_or_missing_station_code")
        elif station_code not in valid_station_codes:
            reasons.append("station_master_record_missing")
        if not record.get("station_name"):
            reasons.append("missing_station_name")

        sequence = _to_int(record.get("stop_sequence"))
        if sequence is None or sequence <= 0:
            reasons.append("invalid_stop_sequence")
        arrival, bad_arrival = _parse_time(record.get("arrival_time"))
        departure, bad_departure = _parse_time(record.get("departure_time"))
        if bad_arrival:
            reasons.append("invalid_arrival_time")
        if bad_departure:
            reasons.append("invalid_departure_time")

        distance = _to_float(record.get("distance_from_origin_km"))
        if _clean_text(record.get("distance_from_origin_km")) is not None and distance is None:
            reasons.append("invalid_distance_value")
        elif distance is not None and distance < 0:
            reasons.append("negative_distance_value")

        arrival_day = _to_int(record.get("arrival_day"))
        departure_day = _to_int(record.get("departure_day"))
        for day_name, day_value in (("arrival_day", arrival_day), ("departure_day", departure_day)):
            if day_value is not None and day_value < 1:
                reasons.append(f"invalid_{day_name}")

        is_halt = _parse_bool(record.get("is_halt"))
        if _clean_text(record.get("is_halt")) is not None and is_halt is None:
            reasons.append("invalid_is_halt")

        if reasons:
            rejected_rows.append({"record_type": "route_stop", "source_index": idx,
                                  "reason": ";".join(reasons), **record})
            continue

        route_key = (train_number, sequence)
        if route_key in seen_route_keys:
            route_duplicates.append({"record_type": "route_stop", "duplicate_key": "train_number+stop_sequence", **record})
            continue
        seen_route_keys.add(route_key)
        cleaned_route_rows.append({
            **record,
            "train_number": train_number,
            "station_code": station_code,
            "stop_sequence": sequence,
            "arrival_time": arrival,
            "departure_time": departure,
            "arrival_day": arrival_day,
            "departure_day": departure_day,
            "distance_from_origin_km": distance,
            "is_halt": is_halt,
        })

    if route_duplicates:
        duplicate_frames.append(pd.DataFrame(route_duplicates))
    cleaned_routes = pd.DataFrame(cleaned_route_rows, columns=ROUTE_COLUMNS)

    rejected = pd.DataFrame(rejected_rows)
    duplicates = pd.concat(duplicate_frames, ignore_index=True, sort=False) if duplicate_frames else pd.DataFrame()
    retained_counts = {
        "trains": int(len(trains)),
        "stations": int(len(stations)),
        "route_stops": int(len(cleaned_routes)),
    }
    summary = {
        "extracted_counts": extracted_counts,
        "retained_counts": retained_counts,
        "rejected_records": int(len(rejected)),
        "duplicate_records_removed": int(len(duplicates)),
        "cleaning_rules": [
            "Trim whitespace and standardise train numbers and station codes to uppercase.",
            "Require a train number and train name for the train dimension.",
            "Require a valid station code and name for the station dimension.",
            "Require route rows to reference a valid train and station dimension record.",
            "Require positive, unique stop sequences per train.",
            "Parse optional arrival and departure times; blank endpoint times remain NULL.",
            "Reject malformed non-blank times, negative route-stop distances, and invalid sequence/day values.",
            "Set impossible negative optional train distance/speed values to NULL rather than using them in metrics.",
            "Preserve optional state, railway zone, city, and coordinate values only when supplied by source; invalid coordinates are nulled.",
            "Remove duplicate train, station, and train-stop natural keys; keep the first source row.",
        ],
    }
    return trains.reset_index(drop=True), stations.reset_index(drop=True), cleaned_routes.reset_index(drop=True), rejected, duplicates, summary
