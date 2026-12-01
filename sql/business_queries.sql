-- RailScope: Indian Railway Route, Train Schedule & Connectivity Analytics
-- Run these statements in pgAdmin 4 after loading data into indian_railway_analytics.
-- State/zone queries will return rows only if the chosen data source supplies those fields.

-- 1. Total trains in the extracted dataset.
SELECT COUNT(*) AS total_trains
FROM trains;

-- 2. Total unique railway stations that appear in the extracted train routes.
SELECT COUNT(DISTINCT station_code) AS total_stations
FROM train_routes;

-- 3. Trains with the highest number of halting stops (derived from route rows).
SELECT train_number, train_name, total_stops, intermediate_stops
FROM trains
WHERE total_stops IS NOT NULL
ORDER BY total_stops DESC, train_number
LIMIT 10;

-- 4. Longest routes based on source distance or a documented route-distance derivation.
SELECT train_number, train_name, route_distance_km, route_distance_source
FROM trains
WHERE route_distance_km IS NOT NULL
ORDER BY route_distance_km DESC, train_number
LIMIT 10;

-- 5. Number of different trains serving each station.
SELECT s.station_code, s.station_name,
       COUNT(DISTINCT r.train_number) AS trains_serving_station
FROM stations s
JOIN train_routes r ON r.station_code = s.station_code
GROUP BY s.station_code, s.station_name
ORDER BY trains_serving_station DESC, s.station_name;

-- 6. Number of stations by state (only when state is supplied by the source or a verified add-on file).
SELECT state, COUNT(*) AS station_count
FROM stations
WHERE state IS NOT NULL AND BTRIM(state) <> ''
GROUP BY state
ORDER BY station_count DESC, state;

-- 7. Average, minimum and maximum derived stop counts per train.
SELECT ROUND(AVG(total_stops)::numeric, 2) AS average_stops,
       MIN(total_stops) AS minimum_stops,
       MAX(total_stops) AS maximum_stops
FROM trains
WHERE total_stops IS NOT NULL;

-- 8. Ten most connected stations in this extracted dataset.
SELECT s.station_code, s.station_name,
       COUNT(DISTINCT r.train_number) AS train_connectivity
FROM stations s
JOIN train_routes r ON r.station_code = s.station_code
GROUP BY s.station_code, s.station_name
ORDER BY train_connectivity DESC, s.station_name
LIMIT 10;

-- 9. Train count by source-provided category.
SELECT COALESCE(train_category, 'Not supplied') AS train_category,
       COUNT(*) AS train_count
FROM trains
GROUP BY COALESCE(train_category, 'Not supplied')
ORDER BY train_count DESC;

-- 10. Average route distance by train type, where route distance is available.
SELECT COALESCE(train_type, 'Not supplied') AS train_type,
       COUNT(*) AS train_count,
       ROUND(AVG(route_distance_km)::numeric, 2) AS average_route_distance_km
FROM trains
WHERE route_distance_km IS NOT NULL
GROUP BY COALESCE(train_type, 'Not supplied')
ORDER BY average_route_distance_km DESC NULLS LAST;

-- 11. JOIN train master, route stops and station master to display a full route.
SELECT t.train_number, t.train_name, s.station_code, s.station_name,
       r.stop_sequence, r.arrival_time, r.departure_time,
       r.distance_from_origin_km, r.is_halt
FROM trains t
JOIN train_routes r ON r.train_number = t.train_number
JOIN stations s ON s.station_code = r.station_code
ORDER BY t.train_number, r.stop_sequence;

-- 12. Find trains passing through a selected station. Change INDB to another station code.
SELECT DISTINCT t.train_number, t.train_name, s.station_code, s.station_name
FROM trains t
JOIN train_routes r ON r.train_number = t.train_number
JOIN stations s ON s.station_code = r.station_code
WHERE s.station_code = 'INDB'
ORDER BY t.train_number;

-- 13. Stations shared by more than one train route.
SELECT s.station_code, s.station_name,
       COUNT(DISTINCT r.train_number) AS train_count
FROM stations s
JOIN train_routes r ON r.station_code = s.station_code
GROUP BY s.station_code, s.station_name
HAVING COUNT(DISTINCT r.train_number) > 1
ORDER BY train_count DESC, s.station_name;

-- 14. Display route details and the correct stop order for every train.
SELECT t.train_number, t.train_name, r.stop_sequence,
       s.station_code, s.station_name, r.arrival_time, r.departure_time
FROM train_routes r
JOIN trains t ON t.train_number = r.train_number
JOIN stations s ON s.station_code = r.station_code
ORDER BY t.train_number, r.stop_sequence;

-- 15. RANK stations by the number of distinct trains serving them.
WITH station_counts AS (
    SELECT s.station_code, s.station_name,
           COUNT(DISTINCT r.train_number) AS train_count
    FROM stations s
    JOIN train_routes r ON r.station_code = s.station_code
    GROUP BY s.station_code, s.station_name
)
SELECT station_code, station_name, train_count,
       RANK() OVER (ORDER BY train_count DESC) AS connectivity_rank
FROM station_counts
ORDER BY connectivity_rank, station_name;

-- 16. ROW_NUMBER assigns an ordered row number to stops within each train.
SELECT train_number, stop_sequence, station_code,
       ROW_NUMBER() OVER (PARTITION BY train_number ORDER BY stop_sequence) AS stop_row_number
FROM train_routes
ORDER BY train_number, stop_row_number;

-- 17. DENSE_RANK states by their number of stations, when state metadata is available.
WITH state_counts AS (
    SELECT state, COUNT(*) AS station_count
    FROM stations
    WHERE state IS NOT NULL AND BTRIM(state) <> ''
    GROUP BY state
)
SELECT state, station_count,
       DENSE_RANK() OVER (ORDER BY station_count DESC) AS state_rank
FROM state_counts
ORDER BY state_rank, state;

-- 18. CTE: trains whose route distance is above the dataset average.
WITH distance_baseline AS (
    SELECT AVG(route_distance_km) AS average_distance
    FROM trains
    WHERE route_distance_km IS NOT NULL
)
SELECT t.train_number, t.train_name, t.route_distance_km,
       ROUND((t.route_distance_km - d.average_distance)::numeric, 2) AS above_average_by_km
FROM trains t
CROSS JOIN distance_baseline d
WHERE t.route_distance_km > d.average_distance
ORDER BY t.route_distance_km DESC;

-- 19. Count trains by source city and destination city.
SELECT COALESCE(src.city, 'City not supplied') AS source_city,
       COALESCE(dst.city, 'City not supplied') AS destination_city,
       COUNT(*) AS train_count
FROM trains t
LEFT JOIN stations src ON src.station_code = t.source_station_code
LEFT JOIN stations dst ON dst.station_code = t.destination_station_code
GROUP BY src.city, dst.city
ORDER BY train_count DESC, source_city, destination_city;

-- 20. Distinct trains serving stations in each state (when state data exists).
-- A train may appear in more than one state because its route can cross state borders.
SELECT s.state,
       COUNT(DISTINCT r.train_number) AS trains_serving_state,
       COUNT(DISTINCT s.station_code) AS stations_in_state
FROM stations s
JOIN train_routes r ON r.station_code = s.station_code
WHERE s.state IS NOT NULL AND BTRIM(s.state) <> ''
GROUP BY s.state
ORDER BY trains_serving_state DESC, s.state;

-- 21. Find trains that run from one selected station to another in route order.
-- Change both station codes to codes present in your extracted dataset.
SELECT DISTINCT t.train_number, t.train_name,
       start_station.station_code AS from_station,
       end_station.station_code AS to_station
FROM train_routes start_station
JOIN train_routes end_station
  ON end_station.train_number = start_station.train_number
 AND end_station.stop_sequence > start_station.stop_sequence
JOIN trains t ON t.train_number = start_station.train_number
WHERE start_station.station_code = 'INDB'
  AND end_station.station_code = 'NDLS'
ORDER BY t.train_number;
