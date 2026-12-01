import json
from pathlib import Path

import pytest

from extraction.railway_api import RailRadarClient, RailwayAPIError


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {"success": True, "data": {"ok": True}}
        self.headers = headers or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.headers = {}
        self.calls = []

    def get(self, url, timeout):
        self.calls.append((url, timeout))
        return self.response


def test_request_uses_bearer_key_and_saves_raw_cache(tmp_path):
    session = FakeSession(FakeResponse(headers={"X-RateLimit-Remaining-Month": "98"}))
    client = RailRadarClient(
        api_key="test-key", session=session, cache_dir=tmp_path / "cache",
        run_dir=tmp_path / "run", request_interval=0,
    )
    payload, mode = client.get_json("trains/12345", "train_12345")
    assert mode == "api"
    assert payload["success"] is True
    assert session.headers["Authorization"] == "Bearer test-key"
    assert (tmp_path / "cache" / "train_12345.json").exists()
    assert (tmp_path / "run" / "train_12345.json").exists()
    assert client.monthly_remaining == 98


def test_cache_does_not_need_api_key_or_network(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "station_INDB.json").write_text(json.dumps({"success": True, "data": {"trains": []}}))
    session = FakeSession(FakeResponse())
    client = RailRadarClient(api_key="", session=session, cache_dir=cache, request_interval=0)
    payload, mode = client.get_json("stations/INDB/trains", "station_INDB")
    assert mode == "cache"
    assert payload["data"]["trains"] == []
    assert session.calls == []


def test_unauthorised_api_key_gives_clear_error(tmp_path):
    session = FakeSession(FakeResponse(status_code=401))
    client = RailRadarClient(api_key="wrong", session=session, cache_dir=tmp_path, request_interval=0)
    with pytest.raises(RailwayAPIError, match="rejected the API key"):
        client.get_json("trains/12345", "train_12345")


def test_missing_key_and_cache_is_reported(tmp_path):
    client = RailRadarClient(api_key="", cache_dir=tmp_path, request_interval=0)
    with pytest.raises(RailwayAPIError, match="RAILRADAR_API_KEY is missing"):
        client.get_json("trains/12345", "train_12345")


def test_http_server_error_is_reported(tmp_path):
    session = FakeSession(FakeResponse(status_code=503))
    client = RailRadarClient(api_key="test", session=session, cache_dir=tmp_path,
                             retries=0, request_interval=0)
    with pytest.raises(RailwayAPIError, match="HTTP error"):
        client.get_json("trains/12345", "train_12345")


def test_extraction_requests_one_full_schedule_per_unique_train(monkeypatch, tmp_path):
    import extraction.railway_api as api_module

    monkeypatch.setattr(api_module, "RAW_API_DIR", tmp_path / "raw")
    monkeypatch.setattr(api_module, "API_RUNS_DIR", tmp_path / "raw" / "runs")

    class StubClient:
        monthly_remaining = 75

        def __init__(self):
            self.calls = []

        def get_json(self, endpoint, cache_name):
            self.calls.append((endpoint, cache_name))
            if endpoint.startswith("stations/"):
                return ({"success": True, "data": {"trains": [
                    {"train": {"number": "12345"}},
                    {"train": {"number": "12345"}},
                    {"train": {"number": "67890"}},
                ]}}, "cache")
            return ({"success": True, "data": {"train": {"number": cache_name.removeprefix("train_")}, "route": []}}, "cache")

    stub = StubClient()
    bundle = api_module.extract_railway_data(
        ["TST"], max_train_schedules=10, client=stub
    )
    assert list(bundle["train_schedules"].keys()) == ["12345", "67890"]
    assert bundle["extraction"]["unique_train_numbers_found"] == 2
    assert bundle["extraction"]["train_schedules_succeeded"] == 2
    assert (tmp_path / "raw" / "latest_bundle.json").exists()
    assert sum(1 for _, cache_name in stub.calls if cache_name.startswith("train_")) == 2


def test_monthly_quota_zero_does_not_retry_429(tmp_path):
    session = FakeSession(FakeResponse(
        status_code=429,
        headers={"X-RateLimit-Remaining-Month": "0", "Retry-After": "60"},
    ))
    client = RailRadarClient(api_key="test", session=session, cache_dir=tmp_path,
                             retries=2, request_interval=0)
    from extraction.railway_api import APIQuotaExhausted
    with pytest.raises(APIQuotaExhausted, match="monthly request quota"):
        client.get_json("trains/12345", "train_12345")
    assert len(session.calls) == 1
