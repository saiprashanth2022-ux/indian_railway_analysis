# RailScope data source notes

## Primary source: RailRadar API

- API landing page: https://railradar.in/indian-railway-api
- API documentation: https://railradar.in/docs
- Quickstart and key activation: https://railradar.in/docs/quickstart
- Train schedule endpoint: `GET https://api.railradar.in/v1/trains/{number}`
- Station timetable endpoint: `GET https://api.railradar.in/v1/stations/{code}/trains`
- Station lookup endpoint (optional manual use): `GET https://api.railradar.in/v1/lookup/search/stations?q={query}`
- Authentication: `Authorization: Bearer <API_KEY>`

The project uses the station timetable endpoint for the configured hub station codes, then requests one full schedule per unique train number discovered from those boards. This gives a reproducible, bounded extraction strategy. The full schedule response documents train number, name, type/category, source and destination, route stops, sequence, arrival/departure time, day, distance and station coordinates. Station boards can provide station name, city, coordinates and station type.

### Free quota and request behaviour

The RailRadar quickstart and rate-limit documentation currently describe a free allowance of 100 requests per month and 10 requests per minute. A pricing page preview has at times displayed a different quota; the code uses the conservative 100-request figure and throttles uncached requests to one every 6.5 seconds. Check the developer dashboard before a run because provider limits can change.

The project defaults to two station hubs (`INDB`, `NDLS`) and up to 25 train schedule requests. These are configurable in `config_data/station_codes.txt` and `.env` (`MAX_TRAIN_SCHEDULES`). Successful responses are cached locally. Use `python main.py --refresh` only when you explicitly need fresh timetable data; it bypasses the cache and consumes quota.

### Source status and limitations

RailRadar is an independent third-party service, not an official Indian Railways, CRIS or IRCTC API. Its terms describe the data as provided “as is” and warn that schedules and other fields can be delayed or inaccurate. The provider describes timetable and route information as part of its compiled railway dataset. This project uses the schedule and station-timetable endpoints, not passenger GPS live-running status.

The API terms allow use in personal apps but prohibit bulk redistribution of API data and prohibit creating a competing data service. Therefore, raw API JSON and locally downloaded source data are excluded from version control and from the generated project ZIP. Keep your API key and raw response data private. Attribute the data to RailRadar in any class demonstration or output based on the API.

Official references:
- https://railradar.in/terms
- https://railradar.in/docs/rate-limits
- https://railradar.in/docs/authentication

## Government open-data check

The Government of India's Open Government Data portal has a Railways sector/catalog. The railway resources located during project preparation were largely aggregate/summary statistics (for example, historical passenger and goods movement/earnings tables), rather than a ready train-number-to-station-stop timetable dataset. Those aggregates do not support this project's route-sequence joins and station connectivity analysis, so they are not silently substituted.

Portal references:
- https://data.gov.in/sector/railways
- https://data.gov.in/catalog/freight-and-passenger-movement-road-transport-and-railways
- https://data.gov.in/catalog/all-india-and-zone-wise-passengers-goods-carried-and-earnings-derived-railways

This is a scoped search result, not a claim that no railway data exists anywhere on data.gov.in. Review the catalog again if the assignment requires a government-only source.

## Optional CSV fallback

If an API key is not available, place a compatible route-level CSV in `data/raw/datasets/`. The input format is documented in `data/raw/datasets/README.txt`. The project does not bundle a made-up or unverified dataset. If a fallback source does not distinguish halting stops from pass-through points, halt-based metrics remain NULL rather than being set to zero. The owner of any fallback CSV must check the publisher's licence and update this document with the exact source URL, licence, retrieval date, dataset version and coverage before running the fallback.

## Data coverage statement for the final demo

Report the counts shown in `outputs/reports/pipeline_summary.json` and `outputs/reports/data_quality_report.json`. The analysis represents only trains found on the configured hub station boards for which a full schedule was successfully retrieved, up to the configured request cap. It must not be described as a complete census of Indian Railways. State and railway-zone analysis is available only if those values are actually supplied by the API or a separately verified CSV source; otherwise they remain NULL and those summaries are empty/skipped.

## Alternative API candidates reviewed

### JodoYatra API

- Documentation: https://jodoyatra.in/en/developers
- Offers full train schedules, station search, dataset-version and dataset-quality endpoints.
- Documents a free developer allowance of 30,000 requests/month and 60 requests/minute, plus pagination and per-record `source` / `lastVerified` fields.
- **Not selected as the default integration:** the provider currently labels the API as early access and says API keys are issued by request. It is a strong alternative if a key is granted, especially when source-level verification metadata is a priority. The project does not assume access that has not been granted.

### API.SH Indian Railways API

- Documentation: https://api.sh/indian-railways-api
- Advertises full train timetables, station lookups, station boards and 1,000 free monthly credits. The example train-schedule call is priced at one credit.
- **Not selected as the default integration:** it uses a credit-based allowance and its legal terms state that individual endpoints are provided without a guarantee of availability. It remains a reasonable option to test if RailRadar access is unavailable.

### Why RailRadar is the project's default

RailRadar was selected for this student project because its train-schedule and station-timetable endpoints are directly documented, it offers a self-service free key activation flow, and its route responses expose the train/station/sequence/time/distance fields needed by the relational model. Public developer-community discussions also show interest in the service, but this is not a formal reliability rating or evidence of uptime. Its free allowance is smaller (100 requests per month), so the extractor uses a small hub list, a 25-schedule cap, conservative pacing and a local cache.

**Decision caveat:** no candidate has been independently load-tested or authenticated with the student's key during project generation. RailRadar is the most practical default based on documented accessibility and community visibility—not a claim that it is objectively the most accurate or reliable railway data provider. If a JodoYatra key is granted before the project demonstration, its published quality and provenance endpoints are worth evaluating against a small RailRadar sample.
