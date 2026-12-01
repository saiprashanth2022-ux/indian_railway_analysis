"""Central configuration for RailScope."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")

PROJECT_NAME = "RailScope"
DATABASE_NAME = "indian_railway_analytics"
RAILRADAR_BASE_URL = os.getenv("RAILRADAR_BASE_URL", "https://api.railradar.in/v1").rstrip("/")
RAILRADAR_API_KEY = os.getenv("RAILRADAR_API_KEY", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "25"))
MAX_TRAIN_SCHEDULES = max(0, int(os.getenv("MAX_TRAIN_SCHEDULES", "25")))
REQUEST_INTERVAL_SECONDS = max(0.0, float(os.getenv("REQUEST_INTERVAL_SECONDS", "6.5")))
MAX_RETRIES = max(0, int(os.getenv("MAX_RETRIES", "2")))

STATION_CODES_FILE = ROOT_DIR / "config_data" / "station_codes.txt"
RAW_API_DIR = ROOT_DIR / "data" / "raw" / "api"
API_CACHE_DIR = RAW_API_DIR / "cache"
API_RUNS_DIR = RAW_API_DIR / "runs"
RAW_DATASETS_DIR = ROOT_DIR / "data" / "raw" / "datasets"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
OUTPUTS_DIR = ROOT_DIR / "outputs"
CHARTS_DIR = OUTPUTS_DIR / "charts"
REPORTS_DIR = OUTPUTS_DIR / "reports"

TRAIN_COLUMNS = [
    "train_number", "train_name", "train_type", "train_category",
    "source_station_code", "source_station_name",
    "destination_station_code", "destination_station_name",
    "route_distance_km_source", "source_total_halts", "avg_speed_kmph",
    "run_days", "data_source", "retrieved_at",
]
STATION_COLUMNS = [
    "station_code", "station_name", "city", "state", "railway_zone",
    "latitude", "longitude", "station_type", "data_source", "retrieved_at",
]
ROUTE_COLUMNS = [
    "train_number", "station_code", "station_name", "stop_sequence",
    "arrival_time", "departure_time", "arrival_day", "departure_day",
    "distance_from_origin_km", "is_halt", "platform", "data_source",
    "retrieved_at",
]


def read_station_codes() -> list[str]:
    """Read unique station codes from the simple project input file."""
    if not STATION_CODES_FILE.exists():
        return []
    codes: list[str] = []
    for line in STATION_CODES_FILE.read_text(encoding="utf-8").splitlines():
        value = line.strip().upper()
        if value and not value.startswith("#") and value not in codes:
            codes.append(value)
    return codes


def database_is_configured() -> bool:
    """Avoid trying to connect when the example placeholder is unchanged."""
    return bool(DATABASE_URL) and "Sql@1919" not in DATABASE_URL.lower()
