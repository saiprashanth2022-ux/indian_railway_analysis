import main
from tests.test_transformation import sample_bundle


def test_full_pipeline_orchestration_with_fixture_data_and_no_database(monkeypatch, tmp_path):
    processed = tmp_path / "processed"
    reports = tmp_path / "reports"
    monkeypatch.setattr(main, "PROCESSED_DIR", processed)
    monkeypatch.setattr(main, "REPORTS_DIR", reports)
    monkeypatch.setattr(main, "_load_or_extract_bundle", lambda **kwargs: sample_bundle())

    import visualization.charts as chart_module
    monkeypatch.setattr(chart_module, "generate_charts", lambda *args, **kwargs: ["fixture_chart.png"])

    result = main.run_pipeline(stage="full", skip_database=True)

    assert result["final_counts"] == {"trains": 1, "stations": 3, "route_stops": 3}
    assert result["database"] == "skipped_by_user"
    assert result["charts_generated"] == ["fixture_chart.png"]
    assert (processed / "trains_cleaned.csv").exists()
    assert (reports / "data_quality_report.json").exists()
    assert (reports / "pipeline_summary.json").exists()
