"""Optional CSV fallback for a separately verified, licensed railway dataset."""
from __future__ import annotations

from pathlib import Path
import pandas as pd

from config import RAW_DATASETS_DIR, ROUTE_COLUMNS, STATION_COLUMNS, TRAIN_COLUMNS

REQUIRED_CSV_COLUMNS = {
    "train_number", "train_name", "stop_sequence", "station_code", "station_name"
}


def load_external_csvs(folder: Path = RAW_DATASETS_DIR) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load flattened route-level CSVs using the documented RailScope input format.

    The caller is responsible for checking the source licence and recording provenance.
    Files are not assumed to be official or trustworthy merely because they are CSVs.
    """
    files = sorted(Path(folder).glob("*.csv"))
    if not files:
        raise FileNotFoundError(
            f"No CSV files found in {folder}. Add a verified route-level CSV or configure a RailRadar API key."
        )
    frames: list[pd.DataFrame] = []
    for file_path in files:
        frame = pd.read_csv(file_path, dtype={"train_number": "string", "station_code": "string"})
        frame.columns = [str(column).strip().lower() for column in frame.columns]
        missing = REQUIRED_CSV_COLUMNS - set(frame.columns)
        if missing:
            raise ValueError(
                f"{file_path.name} is not in RailScope's flattened route CSV format. Missing columns: {sorted(missing)}"
            )
        frame["data_source"] = frame.get("data_source", file_path.name)
        frame["retrieved_at"] = frame.get("retrieved_at", pd.Timestamp.now(tz="UTC").isoformat())
        frames.append(frame)

    combined = pd.concat(frames, ignore_index=True, sort=False)
    train_cols = [column for column in TRAIN_COLUMNS if column in combined.columns]
    route_cols = [column for column in ROUTE_COLUMNS if column in combined.columns]
    station_fields = [
        "station_code", "station_name", "city", "state", "railway_zone", "latitude",
        "longitude", "station_type", "data_source", "retrieved_at",
    ]
    station_cols = [column for column in station_fields if column in combined.columns]
    trains = combined[train_cols].drop_duplicates(subset=["train_number"], keep="first").copy()
    routes = combined[route_cols].copy()
    stations = combined[station_cols].drop_duplicates(subset=["station_code"], keep="first").copy()

    # Include route rows as station records even if the optional station metadata file is absent.
    route_stations = routes[["station_code", "station_name"]].drop_duplicates()
    if not stations.empty:
        stations = stations.merge(route_stations, on="station_code", how="outer", suffixes=("", "_route"))
        stations["station_name"] = stations["station_name"].fillna(stations.get("station_name_route"))
        if "station_name_route" in stations.columns:
            stations = stations.drop(columns=["station_name_route"])
    else:
        stations = route_stations
    for column in STATION_COLUMNS:
        if column not in stations.columns:
            stations[column] = None
    for column in TRAIN_COLUMNS:
        if column not in trains.columns:
            trains[column] = None
    for column in ROUTE_COLUMNS:
        if column not in routes.columns:
            routes[column] = None
    return trains[TRAIN_COLUMNS], stations[STATION_COLUMNS], routes[ROUTE_COLUMNS]
