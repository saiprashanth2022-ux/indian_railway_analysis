import pandas as pd

from extraction.dataset_loader import load_external_csvs


def test_external_csv_loader_reads_flattened_route_records(tmp_path):
    # Controlled test fixture only; this file is not a real railway dataset.
    frame = pd.DataFrame([{
        "train_number": "TEST02", "train_name": "Test CSV Express", "train_type": "Express",
        "source_station_code": "AAA", "source_station_name": "Alpha",
        "destination_station_code": "BBB", "destination_station_name": "Beta",
        "stop_sequence": 1, "station_code": "AAA", "station_name": "Alpha",
        "arrival_time": None, "departure_time": "07:00", "distance_from_origin_km": 0,
        "is_halt": True, "data_source": "Test Fixture",
    }])
    frame.to_csv(tmp_path / "test_routes.csv", index=False)
    trains, stations, routes = load_external_csvs(tmp_path)
    assert trains.iloc[0]["train_number"] == "TEST02"
    assert "AAA" in stations["station_code"].tolist()
    assert routes.iloc[0]["stop_sequence"] == 1
