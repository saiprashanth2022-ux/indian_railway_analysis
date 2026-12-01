# Five-minute RailScope explanation

## 0:00–0:40 — Business problem

Explain that students or planners may want to understand how the trains in an extracted sample connect stations, how many stops trains make, and which stations act as hubs. Clarify that this is a dataset-level analysis, not a complete Indian Railways census.

## 0:40–1:30 — Extraction

Show the RailRadar API source and its documented train schedule and station timetable endpoints. Explain that the program requests timetable boards for selected hubs, finds unique train numbers, and retrieves each full schedule once. API responses are stored as raw JSON before transformation. The API key is kept in `.env`; timeouts, HTTP errors, quota checks, request pacing and response caching are implemented.

## 1:30–2:45 — Transformation and cleaning

Show `trains_cleaned.csv`, `stations_cleaned.csv`, `train_routes_cleaned.csv`, and `rejected_records.csv`. Explain whitespace cleanup, uppercase station/train identifiers, duplicate removal, numeric and time conversion, positive stop-sequence validation, foreign-key checks and optional fields preserved as NULL. Mention that sequence gaps/distance decreases are warnings rather than automatic deletions. Explain derived `total_stops`, `intermediate_stops`, station connectivity and route distance provenance.

## 2:45–4:15 — PostgreSQL and SQL

Show the three tables and their primary/foreign keys. Run query 11 (JOIN route details), query 8 (top connected stations), query 15 (`RANK()`), and query 16 (`ROW_NUMBER()`). Point out the idempotent `ON CONFLICT` loading logic.

## 4:15–5:00 — Findings and limitations

Show charts and the quality report. State the exact extracted train/station/stop counts. Explain that this sample depends on the configured hubs and API response limit; the provider is independent, not official; state and zone summaries remain empty when those fields are not supplied. Close with the ETL sequence: Extract → Transform → Load → SQL analysis.
