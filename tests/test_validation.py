from extraction.normalizer import normalize_railradar_bundle
from transformation.cleaning import clean_dataframes
from transformation.validation import validate_dataframes
from tests.test_transformation import sample_bundle


def test_validation_passes_on_clean_test_fixture():
    trains, stations, routes = normalize_railradar_bundle(sample_bundle())
    trains, stations, routes, *_ = clean_dataframes(trains, stations, routes)
    report = validate_dataframes(trains, stations, routes)
    assert report["status"] == "passed"
    assert report["record_counts"]["route_stops"] == 3
