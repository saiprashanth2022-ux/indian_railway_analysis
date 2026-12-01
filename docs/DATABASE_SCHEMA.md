# RailScope PostgreSQL schema

Database name: `indian_railway_analytics`

The project uses three relational tables. Natural API identifiers provide stable keys so rerunning the load updates records rather than duplicating them.

## `stations`

- `station_code` — primary key, source station identifier.
- `station_name` — station name.
- `city`, `state`, `railway_zone` — optional source/add-on attributes; they remain NULL when unavailable.
- `latitude`, `longitude` — optional source coordinates.
- `station_type` — optional station classification.
- `data_source`, `retrieved_at` — provenance and retrieval time.

## `trains`

- `train_number` — primary key, stored as text.
- `train_name`, `train_type`, `train_category` — source train descriptors.
- `source_station_code`, `destination_station_code` — foreign keys to `stations`.
- `route_distance_km` — source train distance when present, otherwise first-to-last ordered stop distance when both endpoint values exist and the available values do not decrease along the route.
- `route_distance_source` — records which calculation/source was used.
- `source_total_halts` — provider value, kept separate from the derived `total_stops`.
- `total_route_stations`, `total_stops`, `intermediate_stops`, `average_distance_between_stops_km` — derived metrics.
- `avg_speed_kmph`, `run_days` — optional source fields.
- `data_source`, `retrieved_at` — provenance.

## `train_routes`

- `train_number` — foreign key to `trains`.
- `station_code` — foreign key to `stations`.
- `stop_sequence` — source route sequence.
- `arrival_time`, `departure_time`, `arrival_day`, `departure_day` — optional timetable values.
- `distance_from_origin_km` — source distance at that stop, when available.
- `is_halt`, `platform` — optional route-stop fields.
- `data_source`, `retrieved_at` — provenance.
- Composite primary key: `(train_number, stop_sequence)`.

## Relationships

`stations` 1-to-many `trains` as source/destination; `trains` 1-to-many `train_routes`; `stations` 1-to-many `train_routes`.

The `station_connectivity` output is calculated from route rows and is not a permanent database table. SQL can recalculate it, avoiding stale derived values.
