Optional CSV fallback

Put only a railway route-level CSV whose source and licence you have checked in this folder.
The expected format is one row per train stop, with at least these columns:

train_number,train_name,stop_sequence,station_code,station_name

Recommended optional columns:
train_type,train_category,source_station_code,source_station_name,
destination_station_code,destination_station_name,route_distance_km_source,
source_total_halts,avg_speed_kmph,run_days,arrival_time,departure_time,
arrival_day,departure_day,distance_from_origin_km,is_halt,platform,
city,state,railway_zone,latitude,longitude,data_source,retrieved_at

Do not place a synthetic/example dataset here and describe it as real railway data.
Do not place files here unless you are permitted to use them. Record the source URL,
licence, retrieval date and actual geographic/time coverage in docs/DATA_SOURCES.md.
