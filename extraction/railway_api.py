"""RailRadar extraction client and small-hub route collection."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from config import (
    API_CACHE_DIR,
    API_RUNS_DIR,
    MAX_RETRIES,
    RAILRADAR_API_KEY,
    RAILRADAR_BASE_URL,
    REQUEST_TIMEOUT,
    REQUEST_INTERVAL_SECONDS,
    RAW_API_DIR,
)

LOGGER = logging.getLogger(__name__)
SOURCE_NAME = "RailRadar API"


class RailwayAPIError(RuntimeError):
    """Raised when RailRadar returns an unusable response."""


class APIQuotaExhausted(RailwayAPIError):
    """Raised when the response headers show no monthly requests remain."""


def _safe_component(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_") or "item"
    # Preserve ordinary numeric train IDs as readable file names. Add a short
    # digest when sanitising characters so distinct IDs cannot collide.
    if safe != value:
        safe = f"{safe}_{hashlib.sha256(value.encode('utf-8')).hexdigest()[:8]}"
    return safe


class RailRadarClient:
    """Small wrapper with timeouts, limited retries, and local response caching."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = RAILRADAR_BASE_URL,
        timeout: int = REQUEST_TIMEOUT,
        retries: int = MAX_RETRIES,
        cache_dir: Path = API_CACHE_DIR,
        run_dir: Path | None = None,
        refresh: bool = False,
        session: requests.Session | None = None,
        request_interval: float = REQUEST_INTERVAL_SECONDS,
    ) -> None:
        self.api_key = (api_key if api_key is not None else RAILRADAR_API_KEY).strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.run_dir = Path(run_dir) if run_dir else None
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
        self.refresh = refresh
        self.session = session or requests.Session()
        self.session.headers.update({"Accept": "application/json", "User-Agent": "RailScope-Student-ETL/1.0"})
        if self.api_key:
            self.session.headers.update({"Authorization": f"Bearer {self.api_key}"})
        self.monthly_remaining: int | None = None
        self.request_interval = max(0.0, request_interval)
        self.last_request_monotonic: float | None = None

    def get_json(self, endpoint: str, cache_name: str) -> tuple[dict[str, Any], str]:
        """Return one JSON response and note whether it came from cache or API."""
        cache_path = self.cache_dir / f"{_safe_component(cache_name)}.json"
        if cache_path.exists() and not self.refresh:
            with cache_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            self._write_run_copy(cache_name, payload)
            return payload, "cache"

        if not self.api_key:
            raise RailwayAPIError(
                "RAILRADAR_API_KEY is missing and no cached response is available. "
                "Create a free API key and place it in the project's .env file."
            )
        if self.monthly_remaining == 0:
            raise APIQuotaExhausted("RailRadar reports that the monthly request quota is exhausted.")

        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        response: requests.Response | None = None
        for attempt in range(self.retries + 1):
            try:
                if self.last_request_monotonic is not None and self.request_interval > 0:
                    elapsed = time.monotonic() - self.last_request_monotonic
                    if elapsed < self.request_interval:
                        time.sleep(self.request_interval - elapsed)
                response = self.session.get(url, timeout=self.timeout)
                self.last_request_monotonic = time.monotonic()
            except requests.RequestException as exc:
                if attempt >= self.retries:
                    raise RailwayAPIError(f"Network error while requesting {endpoint}: {exc}") from exc
                time.sleep(min(2 ** attempt, 8))
                continue

            if response.status_code == 429:
                remaining_header = response.headers.get("X-RateLimit-Remaining-Month")
                if remaining_header is not None:
                    try:
                        self.monthly_remaining = int(remaining_header)
                    except ValueError:
                        pass
                if self.monthly_remaining == 0:
                    raise APIQuotaExhausted("RailRadar reports that the monthly request quota is exhausted.")
            if response.status_code == 429 and attempt < self.retries:
                retry_after = response.headers.get("Retry-After", "2")
                try:
                    wait_seconds = max(1, min(int(float(retry_after)), 60))
                except ValueError:
                    wait_seconds = 2
                LOGGER.warning("RailRadar rate limit reached; waiting %s seconds before one retry.", wait_seconds)
                time.sleep(wait_seconds)
                continue

            if response.status_code in {500, 502, 503, 504} and attempt < self.retries:
                time.sleep(min(2 ** attempt, 8))
                continue
            break

        assert response is not None
        remaining = response.headers.get("X-RateLimit-Remaining-Month")
        if remaining is not None:
            try:
                self.monthly_remaining = int(remaining)
            except ValueError:
                LOGGER.warning("Could not parse RailRadar monthly quota header: %s", remaining)

        if response.status_code in {401, 403}:
            raise RailwayAPIError(
                f"RailRadar rejected the API key (HTTP {response.status_code}). "
                "Check that the key is active and copied correctly."
            )
        if response.status_code == 404:
            raise RailwayAPIError(f"RailRadar did not find the requested resource: {endpoint}")
        if response.status_code == 429:
            raise APIQuotaExhausted("RailRadar returned HTTP 429. Check the monthly and per-minute limits.")
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise RailwayAPIError(f"RailRadar HTTP error for {endpoint}: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise RailwayAPIError(f"RailRadar returned non-JSON content for {endpoint}.") from exc
        if not isinstance(payload, dict):
            raise RailwayAPIError(f"RailRadar returned an unexpected JSON shape for {endpoint}.")
        if payload.get("success") is False:
            error = payload.get("error") or {}
            raise RailwayAPIError(f"RailRadar API error for {endpoint}: {error}")

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self._write_run_copy(cache_name, payload)
        return payload, "api"

    def _write_run_copy(self, name: str, payload: dict[str, Any]) -> None:
        if self.run_dir:
            path = self.run_dir / f"{_safe_component(name)}.json"
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_railway_data(
    station_codes: list[str],
    max_train_schedules: int = 25,
    refresh: bool = False,
    api_key: str | None = None,
    client: RailRadarClient | None = None,
) -> dict[str, Any]:
    """Collect station boards, then one full schedule per unique train number.

    This keeps the number of calls predictable under the documented free quota.
    The latest raw responses are saved as data/raw/api/latest_bundle.json.
    """
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = API_RUNS_DIR / run_id
    client = client or RailRadarClient(api_key=api_key, run_dir=run_dir, refresh=refresh)

    station_responses: dict[str, dict[str, Any]] = {}
    train_numbers: list[str] = []
    errors: list[dict[str, str]] = []
    request_modes: dict[str, str] = {}

    for code in station_codes:
        code = code.strip().upper()
        if not code:
            continue
        try:
            payload, mode = client.get_json(
                f"stations/{quote(code, safe='')}/trains?includeIntermediate=true",
                f"station_{code}",
            )
            station_responses[code] = payload
            request_modes[f"station:{code}"] = mode
            entries = (payload.get("data") or {}).get("trains") or []
            for entry in entries:
                train = entry.get("train") or {}
                number = str(train.get("number") or "").strip().upper()
                if number and number not in train_numbers:
                    train_numbers.append(number)
        except (RailwayAPIError, requests.RequestException) as exc:
            LOGGER.error("Station board failed for %s: %s", code, exc)
            errors.append({"resource": f"station:{code}", "error": str(exc)})

    if not station_responses:
        raise RailwayAPIError("No station timetable was retrieved. Check the API key and station codes in config_data/station_codes.txt.")

    schedules: dict[str, dict[str, Any]] = {}
    selected_numbers = train_numbers[:max_train_schedules]
    for number in selected_numbers:
        try:
            payload, mode = client.get_json(
                f"trains/{quote(number, safe='')}",
                f"train_{number}",
            )
            schedules[number] = payload
            request_modes[f"train:{number}"] = mode
        except APIQuotaExhausted as exc:
            LOGGER.warning("Stopping schedule extraction to protect the monthly quota: %s", exc)
            errors.append({"resource": f"train:{number}", "error": str(exc)})
            break
        except (RailwayAPIError, requests.RequestException) as exc:
            LOGGER.error("Train schedule failed for %s: %s", number, exc)
            errors.append({"resource": f"train:{number}", "error": str(exc)})

    if not schedules:
        raise RailwayAPIError("No full train schedules were retrieved. Check the API response, station codes, and available quota.")

    bundle = {
        "source": SOURCE_NAME,
        "source_url": "https://railradar.in/indian-railway-api",
        "api_base_url": RAILRADAR_BASE_URL,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "station_codes_requested": station_codes,
        "station_boards": station_responses,
        "train_schedules": schedules,
        "extraction": {
            "station_boards_succeeded": len(station_responses),
            "unique_train_numbers_found": len(train_numbers),
            "train_schedules_requested": len(selected_numbers),
            "train_schedules_succeeded": len(schedules),
            "request_modes": request_modes,
            "monthly_quota_remaining_header": client.monthly_remaining,
            "errors": errors,
        },
    }
    RAW_API_DIR.mkdir(parents=True, exist_ok=True)
    latest_file = RAW_API_DIR / "latest_bundle.json"
    latest_file.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    return bundle
