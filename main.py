"""RailScope ETL entry point. Run: python main.py"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from config import (
    CHARTS_DIR, DATABASE_URL, MAX_TRAIN_SCHEDULES, OUTPUTS_DIR, PROCESSED_DIR,
    RAILRADAR_API_KEY, RAW_API_DIR, REPORTS_DIR, database_is_configured,
    read_station_codes,
)
from extraction.dataset_loader import load_external_csvs
from extraction.normalizer import normalize_railradar_bundle
from extraction.railway_api import RailwayAPIError, extract_railway_data
from transformation.cleaning import clean_dataframes
from transformation.metrics import calculate_station_metrics, calculate_train_metrics
from transformation.validation import validate_dataframes

LOGGER = logging.getLogger("RailScope")
LATEST_BUNDLE = RAW_API_DIR / "latest_bundle.json"


def _write_json(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def _load_or_extract_bundle(refresh: bool, train_limit: int) -> dict[str, Any] | None:
    """Prefer fresh API extraction when keyed; otherwise use a saved raw bundle."""
    if not RAILRADAR_API_KEY and LATEST_BUNDLE.exists() and not refresh:
        LOGGER.info("No API key configured; using the saved raw API bundle.")
        return json.loads(LATEST_BUNDLE.read_text(encoding="utf-8"))
    station_codes = read_station_codes()
    try:
        return extract_railway_data(station_codes, max_train_schedules=train_limit, refresh=refresh)
    except RailwayAPIError as exc:
        if LATEST_BUNDLE.exists() and not refresh:
            LOGGER.warning("API extraction did not complete (%s). Reusing the last saved raw bundle.", exc)
            return json.loads(LATEST_BUNDLE.read_text(encoding="utf-8"))
        LOGGER.warning("RailRadar extraction unavailable: %s", exc)
        return None


def _load_source_frames(bundle: dict[str, Any] | None):
    if bundle is not None:
        LOGGER.info("Normalising raw RailRadar API responses.")
        return normalize_railradar_bundle(bundle), "RailRadar API"
    LOGGER.info("Trying the verified-dataset CSV fallback in data/raw/datasets/.")
    frames = load_external_csvs()
    return frames, "User-supplied verified CSV dataset"


def transform_stage(bundle: dict[str, Any] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    source_frames, source_name = _load_source_frames(bundle)
    trains_raw, stations_raw, routes_raw = source_frames
    trains, stations, routes, rejected, duplicates, transform_summary = clean_dataframes(
        trains_raw, stations_raw, routes_raw
    )
    trains = calculate_train_metrics(trains, routes)
    stations = calculate_station_metrics(stations, routes)
    validation = validate_dataframes(trains, stations, routes)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    trains.to_csv(PROCESSED_DIR / "trains_cleaned.csv", index=False)
    stations.to_csv(PROCESSED_DIR / "stations_cleaned.csv", index=False)
    routes.to_csv(PROCESSED_DIR / "train_routes_cleaned.csv", index=False)
    rejected.to_csv(PROCESSED_DIR / "rejected_records.csv", index=False)
    duplicates.to_csv(PROCESSED_DIR / "duplicates_removed.csv", index=False)
    trains.to_csv(PROCESSED_DIR / "train_metrics.csv", index=False)
    stations.to_csv(PROCESSED_DIR / "station_connectivity.csv", index=False)

    transform_summary["source"] = source_name
    transform_summary["derived_metrics"] = [
        "total_route_stations: distinct station codes in the extracted train route",
        "total_stops: route rows where the API marks isHalt=true",
        "intermediate_stops: halting route rows excluding the first and last route rows",
        "route_distance_km: API train distance when present; otherwise first-to-last ordered stop distance when both endpoint values are present and the available values do not decrease",
        "average_distance_between_stops_km: route distance divided by the number of legs between source-marked halts, where possible",
        "trains_serving_station: distinct trains observed at a station in the extracted routes",
        "unique_connected_stations: other distinct station codes appearing on any of the same extracted train routes",
    ]
    transform_summary["metric_provenance"] = "Derived from the extracted rows; not source-provided fields."
    _write_json(PROCESSED_DIR / "transformation_summary.json", transform_summary)
    _write_json(REPORTS_DIR / "validation_report.json", validation)

    quality = {
        "source": source_name,
        "raw_rows": {"trains": len(trains_raw), "stations": len(stations_raw), "route_stops": len(routes_raw)},
        "cleaned_rows": {"trains": len(trains), "stations": len(stations), "route_stops": len(routes)},
        "rejected_records": len(rejected),
        "duplicate_records_removed": len(duplicates),
        "state_values_supplied": int(stations["state"].notna().sum()) if "state" in stations else 0,
        "railway_zone_values_supplied": int(stations["railway_zone"].notna().sum()) if "railway_zone" in stations else 0,
        "validation": validation,
        "notes": [
            "The output describes only the stations and trains returned by the configured requests/files.",
            "Missing state and railway-zone values are retained as NULL; no reverse-geocoding or guessing is performed.",
            "A blank arrival/departure time is allowed at origins/destinations or where the source omits it.",
        ],
    }
    _write_json(REPORTS_DIR / "data_quality_report.json", quality)
    return trains, stations, routes, {"transform": transform_summary, "validation": validation, "quality": quality}


def _read_processed_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    paths = [PROCESSED_DIR / "trains_cleaned.csv", PROCESSED_DIR / "stations_cleaned.csv", PROCESSED_DIR / "train_routes_cleaned.csv"]
    missing = [path.name for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing processed files: {', '.join(missing)}. Run python main.py --stage transform first.")
    return tuple(pd.read_csv(path) for path in paths)  # type: ignore[return-value]


def _database_stage(trains: pd.DataFrame, stations: pd.DataFrame, routes: pd.DataFrame) -> dict[str, Any] | None:
    if not database_is_configured():
        LOGGER.warning("PostgreSQL load skipped: set a real DATABASE_URL in .env to enable it.")
        return None
    from database.analysis import export_sql_summaries
    from database.connection import create_db_engine
    from database.load_data import load_data

    engine = create_db_engine(DATABASE_URL)
    try:
        loaded = load_data(engine, trains, stations, routes)
        sql_exports = export_sql_summaries(engine)
        return {"load_counts": loaded, "sql_summary_row_counts": sql_exports}
    finally:
        engine.dispose()


def run_pipeline(stage: str = "full", refresh: bool = False, train_limit: int = MAX_TRAIN_SCHEDULES,
                 skip_database: bool = False) -> dict[str, Any]:
    summary: dict[str, Any] = {"project": "RailScope", "stage": stage}
    bundle: dict[str, Any] | None = None

    if stage in {"full", "extract"}:
        bundle = _load_or_extract_bundle(refresh=refresh, train_limit=train_limit)
        if bundle is None:
            if stage == "extract":
                raise RuntimeError("Extraction could not run. Check .env, API key, or raw cache files.")
            # Fallback will attempt a user-supplied, verified CSV dataset in data/raw/datasets/.
        else:
            extraction_summary = bundle.get("extraction", {})
            _write_json(REPORTS_DIR / "extraction_summary.json", extraction_summary)
            summary["extraction"] = extraction_summary
            LOGGER.info("Extracted %s station boards and %s full train schedules.",
                        extraction_summary.get("station_boards_succeeded", 0),
                        extraction_summary.get("train_schedules_succeeded", 0))
        if stage == "extract":
            _write_json(REPORTS_DIR / "pipeline_summary.json", summary)
            return summary

    if stage == "transform":
        if LATEST_BUNDLE.exists():
            bundle = json.loads(LATEST_BUNDLE.read_text(encoding="utf-8"))
        trains, stations, routes, transform_info = transform_stage(bundle)
        summary.update(transform_info)
    elif stage in {"full"}:
        trains, stations, routes, transform_info = transform_stage(bundle)
        summary.update(transform_info)
    elif stage == "load":
        trains, stations, routes = _read_processed_frames()
    else:
        raise ValueError(f"Unknown stage: {stage}")

    # Re-check the exact frames that would be loaded. A failed integrity check
    # prevents foreign-key or duplicate-key errors in PostgreSQL.
    load_validation = validate_dataframes(trains, stations, routes)
    summary["pre_load_validation"] = load_validation
    if stage in {"full", "load"} and not skip_database:
        if load_validation["status"] == "failed":
            LOGGER.error("PostgreSQL load skipped because validation found integrity errors.")
            summary["database"] = "skipped_validation_failed"
        else:
            summary["database"] = _database_stage(trains, stations, routes)
    elif stage in {"full", "load"}:
        summary["database"] = "skipped_by_user"

    if stage == "full":
        from visualization.charts import generate_charts
        charts = generate_charts(trains, stations, routes)
        summary["charts_generated"] = charts
        summary["chart_count"] = len(charts)

    summary["final_counts"] = {"trains": len(trains), "stations": len(stations), "route_stops": len(routes)}
    _write_json(REPORTS_DIR / "pipeline_summary.json", summary)
    LOGGER.info("RailScope stage '%s' completed. Counts: %s", stage, summary["final_counts"])
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="RailScope Indian Railway ETL pipeline")
    parser.add_argument("--stage", choices=["full", "extract", "transform", "load"], default="full",
                        help="Run the complete pipeline or one individual stage.")
    parser.add_argument("--refresh", action="store_true", help="Ignore cached API responses and request fresh data.")
    parser.add_argument("--train-limit", type=int, default=MAX_TRAIN_SCHEDULES,
                        help="Maximum unique full train schedules to request (default from .env: 25).")
    parser.add_argument("--skip-database", action="store_true", help="Run extraction/cleaning/charts without PostgreSQL.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    for directory in [RAW_API_DIR, PROCESSED_DIR, CHARTS_DIR, REPORTS_DIR]:
        directory.mkdir(parents=True, exist_ok=True)
    try:
        run_pipeline(args.stage, args.refresh, max(0, args.train_limit), args.skip_database)
    except Exception as exc:
        LOGGER.exception("Pipeline failed: %s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
