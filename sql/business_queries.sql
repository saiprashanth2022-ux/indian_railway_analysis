
-- RailScope: Indian Railway Route, Train Schedule & Connectivity Analytics
-- Business Problems and SQL Solutions
-- Database: indian_railway_analytics

-- 1.
-- Identify the 10 railway stations served by the highest number of distinct trains.
-- This helps understand station connectivity.

SELECT
    s.station_code,
    s.station_name,
    COUNT(DISTINCT r.train_number) AS train_count
FROM stations s
JOIN train_routes r
    ON s.station_code = r.station_code
GROUP BY
    s.station_code,
    s.station_name
ORDER BY
    train_count DESC,
    s.station_name
LIMIT 10;


-- 2.
-- Rank railway stations based on the number of trains serving them.
-- Stations with equal train counts receive the same rank.

WITH station_counts AS (
    SELECT
        s.station_code,
        s.station_name,
        COUNT(DISTINCT r.train_number) AS train_count
    FROM stations s
    JOIN train_routes r
        ON s.station_code = r.station_code
    GROUP BY
        s.station_code,
        s.station_name
)
SELECT
    station_code,
    station_name,
    train_count,
    DENSE_RANK() OVER (
        ORDER BY train_count DESC
    ) AS station_rank
FROM station_counts
ORDER BY
    station_rank,
    station_name
LIMIT 10;


-- 3.
-- Identify the 10 trains covering the highest number of distinct stations.
-- This helps compare train route coverage.

SELECT
    t.train_number,
    t.train_name,
    COUNT(DISTINCT r.station_code) AS station_count
FROM trains t
JOIN train_routes r
    ON t.train_number = r.train_number
GROUP BY
    t.train_number,
    t.train_name
ORDER BY
    station_count DESC
LIMIT 10;


-- 4
-- Find trains travelling from Indore Junction to Lakshmibai Nagar.
-- The destination must appear after the starting station in route order.

SELECT DISTINCT
    t.train_number,
    t.train_name,
    start_station.station_code AS from_station,
    end_station.station_code AS to_station
FROM train_routes start_station
JOIN train_routes end_station
    ON end_station.train_number = start_station.train_number
    AND end_station.stop_sequence > start_station.stop_sequence
JOIN trains t
    ON t.train_number = start_station.train_number
WHERE start_station.station_code = 'INDB'
  AND end_station.station_code = 'LMNR'
ORDER BY t.train_number;


-- 5.
-- Display the complete route of a selected train in travelling order.
-- This helps passengers understand all the stations on a train's route.

SELECT
    t.train_number,
    t.train_name,
    r.stop_sequence,
    s.station_code,
    s.station_name,
    r.arrival_time,
    r.departure_time
FROM train_routes r
JOIN trains t
    ON t.train_number = r.train_number
JOIN stations s
    ON s.station_code = r.station_code
WHERE r.train_number = '00931'
ORDER BY r.stop_sequence;


-- 6.
-- Find all trains serving Indore Junction.
-- This helps passengers identify train connectivity from a selected station.

SELECT DISTINCT
    t.train_number,
    t.train_name,
    s.station_code,
    s.station_name
FROM trains t
JOIN train_routes r
    ON t.train_number = r.train_number
JOIN stations s
    ON s.station_code = r.station_code
WHERE s.station_code = 'INDB'
ORDER BY t.train_number;


-- 7.
-- Calculate the average, minimum and maximum number of stations
-- covered by trains in the extracted dataset.
-- This helps analyse overall train route coverage.

WITH train_station_counts AS (
    SELECT
        train_number,
        COUNT(DISTINCT station_code) AS station_count
    FROM train_routes
    GROUP BY train_number
)
SELECT
    ROUND(AVG(station_count), 2) AS average_stations,
    MIN(station_count) AS minimum_stations,
    MAX(station_count) AS maximum_stations
FROM train_station_counts;
