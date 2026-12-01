import numpy as np
import pandas as pd

from database.load_data import dataframe_records
from database.schema import SCHEMA_STATEMENTS


def test_dataframe_records_converts_nan_to_none():
    frame = pd.DataFrame([{"station_code": "TST", "latitude": np.nan, "longitude": 12.3}])
    records = dataframe_records(frame, ["station_code", "latitude", "longitude"])
    assert records == [{"station_code": "TST", "latitude": None, "longitude": 12.3}]


def test_schema_contains_expected_relational_tables_and_keys():
    schema = "\n".join(SCHEMA_STATEMENTS).lower()
    assert "create table if not exists stations" in schema
    assert "create table if not exists trains" in schema
    assert "create table if not exists train_routes" in schema
    assert "references stations(station_code)" in schema
    assert "references trains(train_number)" in schema
    assert "primary key (train_number, stop_sequence)" in schema


def test_dataframe_records_restores_nullable_integer_columns():
    frame = pd.DataFrame([{"train_number": "12345", "arrival_day": 2.0, "departure_day": np.nan}])
    records = dataframe_records(frame, ["train_number", "arrival_day", "departure_day"])
    assert records == [{"train_number": "12345", "arrival_day": 2, "departure_day": None}]
    assert isinstance(records[0]["arrival_day"], int)
