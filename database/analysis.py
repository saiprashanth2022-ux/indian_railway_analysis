"""Run a few practical SQL summaries after a successful database load."""
from __future__ import annotations

from pathlib import Path
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from config import REPORTS_DIR

SUMMARY_QUERIES = {
    "top_stations_by_trains": """
        SELECT s.station_code, s.station_name, COUNT(DISTINCT r.train_number) AS trains_serving_station
        FROM stations s JOIN train_routes r ON r.station_code = s.station_code
        GROUP BY s.station_code, s.station_name
        ORDER BY trains_serving_station DESC, s.station_name
        LIMIT 10
    """,
    "top_trains_by_stops": """
        SELECT train_number, train_name, total_stops, intermediate_stops
        FROM trains WHERE total_stops IS NOT NULL
        ORDER BY total_stops DESC, train_number LIMIT 10
    """,
    "longest_routes": """
        SELECT train_number, train_name, route_distance_km
        FROM trains WHERE route_distance_km IS NOT NULL
        ORDER BY route_distance_km DESC, train_number LIMIT 10
    """,
    "train_categories": """
        SELECT COALESCE(train_category, 'Not supplied') AS train_category, COUNT(*) AS train_count
        FROM trains GROUP BY COALESCE(train_category, 'Not supplied')
        ORDER BY train_count DESC
    """,
    "stations_by_state": """
        SELECT state, COUNT(*) AS station_count
        FROM stations WHERE state IS NOT NULL AND BTRIM(state) <> ''
        GROUP BY state ORDER BY station_count DESC, state
    """,
}


def export_sql_summaries(engine: Engine, output_dir: Path = REPORTS_DIR) -> dict[str, int]:
    output_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name, query in SUMMARY_QUERIES.items():
        frame = pd.read_sql(text(query), engine)
        frame.to_csv(output_dir / f"sql_{name}.csv", index=False)
        counts[name] = len(frame)
    return counts
