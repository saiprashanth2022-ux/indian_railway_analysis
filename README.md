# RailScope — Indian Railway Route, Train Schedule & Connectivity Analytics

A beginner-to-intermediate **Python ETL + PostgreSQL** academic project for a Foundations of Data Engineering assignment.

RailScope collects a bounded sample of Indian train timetables, turns nested API responses into relational train, station and route-stop records, validates and cleans the data, loads the result into PostgreSQL, and supports business analysis using SQL.

> **Coverage warning:** RailScope analyses only the trains returned by the configured station timetable boards and successfully retrieved full schedules. It does not represent every train or station in Indian Railways.

## 1. Business problem

A railway route is made up of trains, stations and ordered stops. These records are difficult to analyse when they arrive as nested JSON. RailScope structures the information so a user can answer questions such as:

- Which stations are served by the most trains in this extracted sample?
- Which trains have the most halting stops?
- Which retrieved routes are longest?
- What are the station sequences and scheduled arrival/departure times?
- Which train categories appear in the source data?
- Which stations are connected by several train routes?

## 2. Technology stack

Python 3.11+, Requests, Pandas, NumPy, PostgreSQL, pgAdmin 4, SQLAlchemy, psycopg2-binary, Matplotlib, python-dotenv and Pytest.

No frontend, dashboard, web framework, machine learning, cloud deployment or orchestration is included.

## 3. Data source

**Primary API: [RailRadar Indian Railway API](https://railradar.in/indian-railway-api)**

- [API documentation](https://railradar.in/docs)
- [Quickstart / free API key](https://railradar.in/docs/quickstart)
- Train schedule: `GET /v1/trains/{number}`
- Station timetable: `GET /v1/stations/{code}/trains`
- Authentication: `Authorization: Bearer <API_KEY>`

RailRadar is an independent third-party data provider, not Indian Railways, CRIS or IRCTC. It documents train schedule, station timetable, route sequence, stop times and route distances. The quickstart and rate-limit documentation currently specify a free quota of 100 requests/month and 10 requests/minute. RailScope uses conservative request pacing, limits the schedule requests, caches the successful responses, and does not fetch live GPS data.

The API terms warn that the data is supplied as-is, may be delayed or wrong, and must not be redistributed in bulk. Raw API responses and API keys are therefore not included in this project ZIP. Attribute RailRadar when presenting results.

See [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) for the source review, government open-data check, terms and fallback details.

## 4. Project structure

```text
RailScope_Indian_Railway_Analytics/
├── main.py
├── config.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── config_data/
│   └── station_codes.txt
├── extraction/
│   ├── railway_api.py
│   ├── normalizer.py
│   └── dataset_loader.py
├── transformation/
│   ├── cleaning.py
│   ├── validation.py
│   └── metrics.py
├── database/
│   ├── connection.py
│   ├── schema.py
│   ├── load_data.py
│   └── analysis.py
├── sql/
│   └── business_queries.sql
├── visualization/
│   └── charts.py
├── data/
│   ├── raw/api/
│   ├── raw/datasets/
│   └── processed/
├── outputs/
│   ├── charts/
│   └── reports/
├── tests/
└── docs/
```

## 5. Install on Windows

1. Extract the ZIP and open the `RailScope_Indian_Railway_Analytics` folder in VS Code.
2. Open the VS Code terminal.
3. Install the packages:

```powershell
python -m pip install -r requirements.txt
```

4. Copy `.env.example` to a new file named `.env` in the project root.
5. Create a RailRadar developer account, activate the free API key, and paste it into `.env`:

```text
RAILRADAR_API_KEY=your_actual_key
```

The RailRadar quickstart currently asks the developer to activate API access with a mobile number. Keep the key private. Do not paste it into Python source or submit the `.env` file.

## 6. Configure the station hubs and request cap

Open `config_data/station_codes.txt`. The initial entries (`INDB`, `NDLS`) are the two hub codes used in the provider's API examples. Add other station codes after checking them through the API's station lookup or documentation.

In `.env`, the default request cap is:

```text
MAX_TRAIN_SCHEDULES=25
REQUEST_INTERVAL_SECONDS=6.5
```

A normal uncached full run makes one request per configured hub plus up to the configured number of unique train schedules. The default is designed to stay within the conservative free allowance. The rate pacing can make a first extraction take a few minutes; a cached rerun is much faster. Do not increase the cap without checking the latest dashboard quota.

## 7. PostgreSQL and pgAdmin setup

1. Open pgAdmin 4 and connect to your local PostgreSQL server.
2. Right-click **Databases → Create → Database**.
3. Enter this database name:

```text
indian_railway_analytics
```

4. Save.
5. In the project `.env`, update `DATABASE_URL` using your own local PostgreSQL username and password:

```text
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/indian_railway_analytics
```

Replace `postgres` if your database username is different. Replace `YOUR_PASSWORD` with the password you chose during PostgreSQL setup. Do not add quotes around the URL. Do not edit the Python files to change credentials.

The Python pipeline creates the three tables inside the database. The database itself must exist before the pipeline runs.

## 8. Run the ETL pipeline

From the project root:

```powershell
python main.py
```

The default `full` stage runs extraction, transformation, PostgreSQL loading (when `DATABASE_URL` is configured), SQL summary exports and charts.

You can also run one stage:

```powershell
python main.py --stage extract
python main.py --stage transform
python main.py --stage load
```

Useful options:

```powershell
python main.py --refresh
python main.py --train-limit 15
python main.py --skip-database
```

- `--refresh` bypasses the local API cache and spends new API requests.
- `--train-limit` overrides the maximum full train schedules for that run.
- `--skip-database` runs extraction, cleaning and charts without PostgreSQL.
- To run `--stage transform`, a saved raw bundle or compatible CSV input must exist.
- To run `--stage load`, first run transformation so the processed CSV files exist.

If no API key or cached responses are available, RailScope attempts the optional CSV fallback described in the next section. It does not create fake records.

## 9. Optional CSV fallback

No ready-to-use official train-number-to-station-stop timetable dataset was identified in the Railways section of data.gov.in during preparation. The located official examples were aggregate passenger/goods movement or earnings statistics, not complete route-stop rows suitable for this project.

If you obtain another verified and licensed route-level dataset, place it in `data/raw/datasets/`. Required columns and optional fields are documented in `data/raw/datasets/README.txt`. Add the exact publisher, URL, licence, retrieval date and coverage to `docs/DATA_SOURCES.md`. A random CSV file is not automatically a trustworthy source.

## 10. Data transformation and cleaning

The pipeline uses Pandas to:

- Trim and standardise train numbers and station codes.
- Remove duplicate train numbers, station codes and `(train_number, stop_sequence)` rows.
- Validate train numbers, station codes, station names and positive stop sequence values.
- Parse optional arrival/departure times and numeric values.
- Keep legitimate blank endpoint times as NULL.
- Reject malformed non-blank times, negative per-stop distance values and route stops with missing parent keys.
- Set impossible negative train-level source distance/speed values to NULL so they cannot produce invalid metrics.
- Keep missing city/state/zone/timing/distance values as NULL instead of inventing them.
- Validate latitude/longitude ranges and null invalid coordinates.
- Report route sequence gaps and decreasing distance values as warnings; these are not blindly deleted.
- Keep halt-based metrics NULL if a fallback source does not identify which route points are actual halts.

The pipeline separates source fields from derived metrics. `source_total_halts` and `route_distance_km_source` preserve provider values. `total_stops`, `intermediate_stops`, `total_route_stations`, `average_distance_between_stops_km` (using source-marked halts only), and station connectivity are calculated from the cleaned route rows. Route distance uses the provider's train distance when available; otherwise, it is derived from the first and last ordered stop-distance values only when both endpoint values are present and the available values do not decrease along the route. The derivation is labelled in `route_distance_source`.

## 11. PostgreSQL tables

- `stations`: station code, name, city/state/zone where supplied, coordinates and provenance.
- `trains`: train descriptors, source/destination references, distance and stop metrics.
- `train_routes`: one row per train stop, with ordered sequence, times, day, distance and halt indicator.

Natural identifiers are primary keys and foreign keys connect the tables. Loading uses `INSERT ... ON CONFLICT DO UPDATE`, so running the ETL again updates the same train/station/stop records instead of creating duplicates.

See [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md).

## 12. Business SQL analysis

Open `sql/business_queries.sql` in pgAdmin 4 with the `indian_railway_analytics` database selected. It contains 21 commented queries demonstrating:

- `COUNT`, `AVG`, `MIN`, `MAX`, `ORDER BY`, `WHERE` and `HAVING`.
- `GROUP BY` and `JOIN` across trains, stations and route stops.
- CTEs and a subquery-style average comparison.
- Window functions: `RANK()`, `ROW_NUMBER()` and `DENSE_RANK()`.

Queries 12 and 21 use `'INDB'` / `'NDLS'` as station examples; change them to codes present in your own loaded data. State-ranking and state-connectivity queries execute but return no rows if state values are not available in the source.

## 13. Charts and reports

When enough real data is available, the pipeline saves static Matplotlib charts in `outputs/charts/`, such as top stations by number of trains, top trains by stops, route distance distribution, distance-vs-stops and category counts. State charts are generated only when state data exists.

The pipeline also creates:

- `data/raw/api/latest_bundle.json` — latest combined raw API responses.
- `data/raw/api/runs/` and `data/raw/api/cache/` — raw response snapshots and cache.
- `data/processed/trains_cleaned.csv`
- `data/processed/stations_cleaned.csv`
- `data/processed/train_routes_cleaned.csv`
- `data/processed/train_metrics.csv`
- `data/processed/station_connectivity.csv`
- `data/processed/rejected_records.csv`
- `data/processed/duplicates_removed.csv`
- `outputs/reports/extraction_summary.json`
- `outputs/reports/transformation_summary.json`
- `outputs/reports/data_quality_report.json`
- `outputs/reports/validation_report.json`
- `outputs/reports/pipeline_summary.json`
- `outputs/reports/sql_*.csv` — SQL summary exports when PostgreSQL loading succeeds.

Charts and reports contain only data returned by the source or metrics calculated from those rows. Empty outputs are not filled with dummy records.

## 14. Testing

Tests use controlled fixtures and mocked HTTP responses. The fixture records exist only to verify code; they are not presented as extracted railway data.

```powershell
python -m pytest -q
```

The tests cover API request/authentication and quota handling, extraction de-duplication, response normalisation, CSV loading, cleaning edge cases, derived metrics, referential integrity, fixture-driven pipeline orchestration, chart generation, SQL schema shape and DataFrame-to-database conversion. They do not require a real API key or running PostgreSQL server.

## 15. Limitations and assumptions

- RailRadar is an independent third-party API, not an official government railway API.
- Live API extraction has not been authenticated during project generation because no personal API key was supplied. The documented endpoints and schemas were reviewed; run the project with your own key to verify your account's live access.
- PostgreSQL integration code and DDL are included, but a live local PostgreSQL server was not available for an end-to-end connection test in this environment.
- The sample is bounded by selected station hubs and the configured train-schedule cap.
- Station state and railway zone are not assumed. If the source does not return them, those values stay NULL and state/zone summaries have no rows.
- Timetables may change. This is schedule/connectivity analysis, not a guarantee of live train movement or operational status.

## 16. Five-minute presentation flow

Use [`docs/FIVE_MINUTE_DEMO.md`](docs/FIVE_MINUTE_DEMO.md) for a simple evaluation script. In the final presentation, state the actual counts from your own pipeline reports rather than quoting made-up figures.
