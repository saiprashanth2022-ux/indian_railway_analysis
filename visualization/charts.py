"""Create modest, static Matplotlib charts from the actual cleaned dataset."""
from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from config import CHARTS_DIR


def _save_bar(frame: pd.DataFrame, label_col: str, value_col: str, title: str,
              x_label: str, output_path: Path, limit: int = 10) -> bool:
    if frame.empty or label_col not in frame or value_col not in frame:
        return False
    plot_data = frame[[label_col, value_col]].dropna().sort_values(value_col, ascending=False).head(limit)
    if plot_data.empty:
        return False
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.bar(plot_data[label_col].astype(str), plot_data[value_col])
    ax.set_title(title)
    ax.set_xlabel(x_label)
    ax.set_ylabel(value_col.replace("_", " ").title())
    ax.tick_params(axis="x", labelrotation=35)
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)
    return True


def generate_charts(trains: pd.DataFrame, stations: pd.DataFrame,
                    routes: pd.DataFrame, output_dir: Path = CHARTS_DIR) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    # Remove previous chart images first so a chart skipped for the current
    # dataset cannot remain on disk and be mistaken for a current result.
    for old_chart in output_dir.glob("*.png"):
        old_chart.unlink()
    generated: list[str] = []

    station_labels = stations.copy()
    if "station_label" not in station_labels and {"station_code", "station_name"}.issubset(station_labels.columns):
        station_labels["station_label"] = station_labels["station_code"].astype(str) + " - " + station_labels["station_name"].astype(str)
    if _save_bar(station_labels, "station_label", "trains_serving_station",
                 "Top Stations by Number of Trains in Extracted Routes", "Station", output_dir / "top_stations_by_trains.png"):
        generated.append("top_stations_by_trains.png")

    if _save_bar(trains, "train_number", "total_stops",
                 "Trains with the Most Halting Stops", "Train number", output_dir / "top_trains_by_stops.png"):
        generated.append("top_trains_by_stops.png")

    if not trains.empty and "train_category" in trains.columns:
        categories = trains.copy()
        categories["train_category"] = categories["train_category"].fillna("Not supplied")
        category_counts = categories.groupby("train_category", as_index=False).size().rename(columns={"size": "train_number_count"})
        if _save_bar(category_counts, "train_category", "train_number_count",
                     "Train Count by Source-Provided Category", "Train category", output_dir / "trains_by_category.png"):
            generated.append("trains_by_category.png")

    if not trains.empty and "route_distance_km" in trains.columns:
        distance_values = pd.to_numeric(trains["route_distance_km"], errors="coerce").dropna()
        if len(distance_values) >= 2:
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.hist(distance_values, bins=min(10, max(4, len(distance_values) // 2)))
            ax.set_title("Route Distance Distribution")
            ax.set_xlabel("Route distance (km)")
            ax.set_ylabel("Number of trains")
            fig.tight_layout()
            fig.savefig(output_dir / "route_distance_distribution.png", dpi=160)
            plt.close(fig)
            generated.append("route_distance_distribution.png")

    if not trains.empty and {"route_distance_km", "total_stops"}.issubset(trains.columns):
        points = trains[["route_distance_km", "total_stops"]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(points) >= 2:
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.scatter(points["total_stops"], points["route_distance_km"])
            ax.set_title("Route Distance vs Number of Halting Stops")
            ax.set_xlabel("Halting stops")
            ax.set_ylabel("Route distance (km)")
            fig.tight_layout()
            fig.savefig(output_dir / "distance_vs_stops.png", dpi=160)
            plt.close(fig)
            generated.append("distance_vs_stops.png")

    states = stations[stations.get("state", pd.Series(dtype="object")).notna()].copy() if not stations.empty else pd.DataFrame()
    if not states.empty:
        state_counts = states.groupby("state", as_index=False).size().rename(columns={"size": "station_count"})
        if _save_bar(state_counts, "state", "station_count", "Stations by State (Source-Supplied Data Only)",
                     "State", output_dir / "stations_by_state.png"):
            generated.append("stations_by_state.png")
    return generated
