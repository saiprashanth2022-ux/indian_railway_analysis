"""Derived metrics calculated from the cleaned route records."""
from __future__ import annotations

import pandas as pd


def calculate_train_metrics(trains: pd.DataFrame, routes: pd.DataFrame) -> pd.DataFrame:
    result = trains.copy()
    if result.empty:
        for column in ["total_route_stations", "total_stops", "intermediate_stops", "route_distance_km", "average_distance_between_stops_km", "route_distance_source"]:
            result[column] = pd.Series(dtype="object")
        return result

    metrics: list[dict] = []
    for train_number, group in routes.groupby("train_number"):
        group = group.sort_values("stop_sequence")
        halt_values = group["is_halt"]
        has_halt_information = halt_values.notna().any()
        halt_mask = halt_values.map(lambda value: value is True)
        total_route_stations = int(group["station_code"].nunique())
        # If a CSV source does not identify halts vs pass-through points, the
        # stop count is unknown (NULL), not zero.
        total_stops = int(halt_mask.sum()) if has_halt_information else None
        interior = group.iloc[1:-1] if len(group) > 2 else group.iloc[0:0]
        intermediate_stops = (
            int(interior["is_halt"].fillna(False).astype(bool).sum())
            if has_halt_information else None
        )
        source_distance = pd.to_numeric(result.loc[result["train_number"] == train_number, "route_distance_km_source"], errors="coerce")
        source_distance_value = source_distance.dropna().iloc[0] if not source_distance.dropna().empty else None
        # Source stop distances should progress along the ordered route. Only
        # derive total distance only when both route endpoints have distance
        # values and all available ordered values do not regress; this avoids
        # under-counting a route whose origin distance is missing.
        ordered_distances = pd.to_numeric(group["distance_from_origin_km"], errors="coerce")
        non_null_distances = ordered_distances.dropna()
        endpoints_have_distances = (
            len(ordered_distances) >= 2
            and pd.notna(ordered_distances.iloc[0])
            and pd.notna(ordered_distances.iloc[-1])
        )
        monotonic_distance = (
            endpoints_have_distances
            and len(non_null_distances) >= 2
            and bool((non_null_distances.diff().dropna() >= 0).all())
        )
        derived_distance = (
            float(ordered_distances.iloc[-1] - ordered_distances.iloc[0])
            if monotonic_distance else None
        )
        route_distance = float(source_distance_value) if source_distance_value is not None else derived_distance
        distance_source = "RailRadar train.distance" if source_distance_value is not None else ("derived from first and last ordered stop distances" if derived_distance is not None else "unavailable")
        # Average distance is based on halting stops only, not pass-through route points.
        halt_group = group[halt_mask].sort_values("stop_sequence")
        halt_legs = max(len(halt_group) - 1, 0)
        avg_leg = (
            route_distance / halt_legs
            if has_halt_information and route_distance is not None and halt_legs > 0
            else None
        )
        metrics.append({
            "train_number": train_number,
            "total_route_stations": total_route_stations,
            "total_stops": total_stops,
            "intermediate_stops": intermediate_stops,
            "route_distance_km": route_distance,
            "average_distance_between_stops_km": avg_leg,
            "route_distance_source": distance_source,
        })
    metric_frame = pd.DataFrame(metrics)
    result = result.merge(metric_frame, on="train_number", how="left")
    return result


def calculate_station_metrics(stations: pd.DataFrame, routes: pd.DataFrame) -> pd.DataFrame:
    result = stations.copy()
    if result.empty:
        result["trains_serving_station"] = pd.Series(dtype="int64")
        result["unique_connected_stations"] = pd.Series(dtype="int64")
        return result
    serving = routes.groupby("station_code")["train_number"].nunique().rename("trains_serving_station") if not routes.empty else pd.Series(dtype="int64", name="trains_serving_station")
    connectivity: dict[str, set[str]] = {}
    for _, group in routes.groupby("train_number"):
        codes = set(group["station_code"].dropna().astype(str))
        for code in codes:
            connectivity.setdefault(code, set()).update(codes - {code})
    result = result.merge(serving.reset_index(), on="station_code", how="left")
    result["trains_serving_station"] = result["trains_serving_station"].fillna(0).astype(int)
    result["unique_connected_stations"] = result["station_code"].map(lambda code: len(connectivity.get(code, set())))
    result["connectivity_rank"] = result["trains_serving_station"].rank(method="min", ascending=False).astype(int)
    return result
