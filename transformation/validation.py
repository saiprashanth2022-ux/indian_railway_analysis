"""Post-cleaning integrity checks and data quality reporting."""
from __future__ import annotations

from typing import Any
import pandas as pd


def validate_dataframes(
    trains: pd.DataFrame, stations: pd.DataFrame, routes: pd.DataFrame
) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    if trains["train_number"].duplicated().any():
        issues.append({"severity": "error", "check": "unique_train_number", "count": int(trains["train_number"].duplicated().sum())})
    if stations["station_code"].duplicated().any():
        issues.append({"severity": "error", "check": "unique_station_code", "count": int(stations["station_code"].duplicated().sum())})
    if routes.duplicated(subset=["train_number", "stop_sequence"]).any():
        issues.append({"severity": "error", "check": "unique_train_stop_sequence", "count": int(routes.duplicated(subset=["train_number", "stop_sequence"]).sum())})

    train_ids = set(trains["train_number"].astype(str))
    station_ids = set(stations["station_code"].astype(str))
    missing_trains = int((~routes["train_number"].astype(str).isin(train_ids)).sum()) if not routes.empty else 0
    missing_stations = int((~routes["station_code"].astype(str).isin(station_ids)).sum()) if not routes.empty else 0
    if missing_trains:
        issues.append({"severity": "error", "check": "route_train_foreign_key", "count": missing_trains})
    if missing_stations:
        issues.append({"severity": "error", "check": "route_station_foreign_key", "count": missing_stations})

    trains_without_route = int((~trains["train_number"].astype(str).isin(set(routes["train_number"].astype(str)))).sum()) if not trains.empty else 0
    if trains_without_route:
        issues.append({
            "severity": "warning",
            "check": "train_without_route_rows",
            "count": trains_without_route,
            "note": "Train master information is retained, but route-level metrics and route joins will be unavailable for those trains.",
        })

    endpoint_reference_errors = 0
    for column in ["source_station_code", "destination_station_code"]:
        if column in trains:
            values = trains[column].dropna().astype(str)
            endpoint_reference_errors += int((~values.isin(station_ids)).sum())
    if endpoint_reference_errors:
        issues.append({
            "severity": "error",
            "check": "train_endpoint_station_foreign_key",
            "count": endpoint_reference_errors,
            "note": "An endpoint code has no station-master row; add verified station metadata or leave that optional reference NULL.",
        })

    sequence_gaps = 0
    distance_regressions = 0
    for train_number, group in routes.groupby("train_number"):
        ordered = group.sort_values("stop_sequence")
        sequences = ordered["stop_sequence"].dropna().astype(int).tolist()
        if sequences and sequences[0] != 1:
            sequence_gaps += 1
        sequence_gaps += sum(1 for left, right in zip(sequences, sequences[1:]) if right - left > 1)
        distances = pd.to_numeric(ordered["distance_from_origin_km"], errors="coerce").dropna()
        if len(distances) > 1:
            distance_regressions += int((distances.diff().dropna() < 0).sum())
    if sequence_gaps:
        issues.append({"severity": "warning", "check": "non_consecutive_stop_sequence", "count": sequence_gaps,
                       "note": "Missing leading sequence values and internal gaps are reported, not rejected; the source may omit some route points."})
    if distance_regressions:
        issues.append({"severity": "warning", "check": "distance_decreases_along_route", "count": distance_regressions,
                       "note": "Kept for inspection; route reversals or source anomalies may explain decreases."})

    null_counts = {
        "train_type": int(trains["train_type"].isna().sum()) if "train_type" in trains else 0,
        "train_category": int(trains["train_category"].isna().sum()) if "train_category" in trains else 0,
        "route_distance_km_source": int(trains["route_distance_km_source"].isna().sum()) if "route_distance_km_source" in trains else 0,
        "station_city": int(stations["city"].isna().sum()) if "city" in stations else 0,
        "station_state": int(stations["state"].isna().sum()) if "state" in stations else 0,
        "station_railway_zone": int(stations["railway_zone"].isna().sum()) if "railway_zone" in stations else 0,
        "arrival_time": int(routes["arrival_time"].isna().sum()) if "arrival_time" in routes else 0,
        "departure_time": int(routes["departure_time"].isna().sum()) if "departure_time" in routes else 0,
        "is_halt": int(routes["is_halt"].isna().sum()) if "is_halt" in routes else 0,
        "distance_from_origin_km": int(routes["distance_from_origin_km"].isna().sum()) if "distance_from_origin_km" in routes else 0,
    }
    return {
        "status": "passed_with_warnings" if any(item["severity"] == "warning" for item in issues) else ("failed" if any(item["severity"] == "error" for item in issues) else "passed"),
        "record_counts": {"trains": len(trains), "stations": len(stations), "route_stops": len(routes)},
        "null_counts_optional_or_source_fields": null_counts,
        "issues": issues,
    }
