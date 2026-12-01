import pandas as pd
from extraction.normalizer import normalize_railradar_bundle
from transformation.cleaning import clean_dataframes
from transformation.metrics import calculate_station_metrics, calculate_train_metrics
from visualization.charts import generate_charts
from tests.test_transformation import sample_bundle


def test_charts_are_created_only_from_provided_cleaned_test_rows(tmp_path):
    raw_trains, raw_stations, raw_routes = normalize_railradar_bundle(sample_bundle())
    trains, stations, routes, *_ = clean_dataframes(raw_trains, raw_stations, raw_routes)
    trains = calculate_train_metrics(trains, routes)
    stations = calculate_station_metrics(stations, routes)
    created = generate_charts(trains, stations, routes, tmp_path)
    assert "top_stations_by_trains.png" in created
    assert (tmp_path / "top_stations_by_trains.png").exists()
    assert all((tmp_path / name).exists() for name in created)


def test_chart_generation_removes_stale_images_for_empty_current_data(tmp_path):
    stale = tmp_path / "stations_by_state.png"
    stale.write_bytes(b"old chart")
    generated = generate_charts(pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), tmp_path)
    assert generated == []
    assert not stale.exists()
