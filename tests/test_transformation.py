import pandas as pd

from extraction.normalizer import normalize_railradar_bundle
from transformation.cleaning import clean_dataframes
from transformation.metrics import calculate_station_metrics, calculate_train_metrics


def sample_bundle():
    # Controlled test fixture only; these values are not real railway records.
    return {
        "retrieved_at_utc": "2026-12-01T00:00:00+00:00",
        "station_boards": {
            "TST": {"data": {"station": {"code": "TST", "name": "Test Central", "city": "Test City", "lat": 12.0, "lng": 77.0}}}
        },
        "train_schedules": {
            "TEST01": {"data": {
                "train": {
                    "number": "TEST01", "name": "Test Express", "type": "Express",
                    "category": "Test", "source": {"code": "TST", "name": "Test Central"},
                    "destination": {"code": "END", "name": "End Station"},
                    "distance": 100.0, "totalHalts": 3, "runDays": ["mon", "wed"],
                },
                "route": [
                    {"sequence": 1, "station": {"code": "TST", "name": "Test Central"}, "departure": "08:00", "distance": 0, "isHalt": True},
                    {"sequence": 2, "station": {"code": "MID", "name": "Middle Station"}, "arrival": "09:00", "departure": "09:05", "distance": 50, "isHalt": True},
                    {"sequence": 3, "station": {"code": "END", "name": "End Station"}, "arrival": "10:00", "distance": 100, "isHalt": True},
                ],
            }}
        },
    }


def test_railradar_normalizer_reads_train_and_stop_fields():
    trains, stations, routes = normalize_railradar_bundle(sample_bundle())
    assert trains.loc[0, "train_number"] == "TEST01"
    assert len(stations) == 3
    assert routes["stop_sequence"].tolist() == [1, 2, 3]
    assert routes.loc[0, "departure_time"] == "08:00"


def test_cleaning_removes_duplicate_stops_and_rejects_bad_sequence():
    trains, stations, routes = normalize_railradar_bundle(sample_bundle())
    routes = pd.concat([routes, routes.iloc[[1]], routes.iloc[[2]].assign(stop_sequence=-1)], ignore_index=True)
    clean_trains, clean_stations, clean_routes, rejected, duplicates, summary = clean_dataframes(trains, stations, routes)
    assert len(clean_trains) == 1
    assert len(clean_stations) == 3
    assert len(clean_routes) == 3
    assert len(rejected) == 1
    assert len(duplicates) == 1
    assert summary["retained_counts"]["route_stops"] == 3


def test_blank_arrival_and_departure_are_allowed_for_endpoints():
    trains, stations, routes = normalize_railradar_bundle(sample_bundle())
    clean_trains, clean_stations, clean_routes, rejected, _, _ = clean_dataframes(trains, stations, routes)
    assert rejected.empty
    assert pd.isna(clean_routes.iloc[0]["arrival_time"])
    assert pd.isna(clean_routes.iloc[-1]["departure_time"])


def test_derived_route_and_connectivity_metrics():
    trains, stations, routes = normalize_railradar_bundle(sample_bundle())
    clean_trains, clean_stations, clean_routes, *_ = clean_dataframes(trains, stations, routes)
    train_metrics = calculate_train_metrics(clean_trains, clean_routes)
    station_metrics = calculate_station_metrics(clean_stations, clean_routes)
    assert train_metrics.loc[0, "total_route_stations"] == 3
    assert train_metrics.loc[0, "total_stops"] == 3
    assert train_metrics.loc[0, "intermediate_stops"] == 1
    assert train_metrics.loc[0, "route_distance_km"] == 100.0
    assert station_metrics["unique_connected_stations"].max() == 2


def test_missing_station_master_name_is_filled_from_train_endpoint_metadata():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    raw_stations.loc[raw_stations["station_code"] == "TST", "station_name"] = None
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        raw_trains, raw_stations, raw_routes
    )
    station_name = stations.loc[stations["station_code"] == "TST", "station_name"].iloc[0]
    assert station_name == "Test Central"
    assert rejected.empty


def test_negative_optional_train_distance_and_speed_are_nulled():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    raw_trains.loc[0, "route_distance_km_source"] = -10
    raw_trains.loc[0, "avg_speed_kmph"] = -5
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        raw_trains, raw_stations, raw_routes
    )
    assert pd.isna(trains.loc[0, "route_distance_km_source"])
    assert pd.isna(trains.loc[0, "avg_speed_kmph"])
    assert rejected.empty


def test_route_distance_is_not_derived_when_source_stop_distances_regress():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    raw_trains.loc[0, "route_distance_km_source"] = None
    raw_routes.loc[:, "distance_from_origin_km"] = [0, 100, 90]
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        raw_trains, raw_stations, raw_routes
    )
    train_metrics = calculate_train_metrics(trains, routes)
    assert pd.isna(train_metrics.loc[0, "route_distance_km"])
    assert train_metrics.loc[0, "route_distance_source"] == "unavailable"


def test_halt_metrics_remain_null_when_source_does_not_identify_halts():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    raw_trains.loc[0, "route_distance_km_source"] = None
    raw_routes["is_halt"] = None
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        raw_trains, raw_stations, raw_routes
    )
    metrics = calculate_train_metrics(trains, routes)
    assert pd.isna(metrics.loc[0, "total_stops"])
    assert pd.isna(metrics.loc[0, "intermediate_stops"])
    assert pd.isna(metrics.loc[0, "average_distance_between_stops_km"])


def test_validation_detects_missing_train_endpoint_station_reference():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    trains, stations, routes, *_ = clean_dataframes(raw_trains, raw_stations, raw_routes)
    stations = stations[stations["station_code"] != "END"]
    from transformation.validation import validate_dataframes
    validation = validate_dataframes(trains, stations, routes)
    checks = {issue["check"] for issue in validation["issues"]}
    assert validation["status"] == "failed"
    assert "train_endpoint_station_foreign_key" in checks


def test_missing_route_stop_name_is_filled_from_station_dimension():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    raw_routes.loc[raw_routes["station_code"] == "MID", "station_name"] = None
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        raw_trains, raw_stations, raw_routes
    )
    middle_stop = routes.loc[routes["station_code"] == "MID"].iloc[0]
    assert middle_stop["station_name"] == "Middle Station"
    assert rejected.empty


def test_train_number_with_provider_supported_spaces_is_valid():
    bundle = sample_bundle()
    original = bundle["train_schedules"].pop("TEST01")
    original["data"]["train"]["number"] = "7-SPL 1"
    bundle["train_schedules"]["7-SPL 1"] = original
    trains_raw, stations_raw, routes_raw = normalize_railradar_bundle(bundle)
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        trains_raw, stations_raw, routes_raw
    )
    assert trains.iloc[0]["train_number"] == "7-SPL 1"
    assert rejected.empty


def test_route_distance_is_not_derived_when_origin_distance_is_missing():
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    raw_trains.loc[0, "route_distance_km_source"] = None
    raw_routes["distance_from_origin_km"] = pd.Series([float("nan"), 50.0, 100.0], dtype="float64")
    trains, stations, routes, rejected, duplicates, summary = clean_dataframes(
        raw_trains, raw_stations, raw_routes
    )
    train_metrics = calculate_train_metrics(trains, routes)
    assert pd.isna(train_metrics.loc[0, "route_distance_km"])
