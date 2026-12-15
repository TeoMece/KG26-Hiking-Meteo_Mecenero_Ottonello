# Information Gathering (Phase 1 – data layer)

`download_data.py` collects the data-layer resources for the purpose and saves them in `raw/` **exactly as the sources return them**.
Nothing is renamed, cleaned or filtered here: according to the iTelos lectures (L12 slides 27–28, L17 slides 18, 41, 42), that is done in **Language Definition (Phase 2)**, after the language terms are fixed.

```bash
python3 download_data.py            # downloads only the files missing in raw/
python3 download_data.py --summary  # prints what is in raw/
```

Delete a file in `raw/` to download it again. Weather and snow cover the window `WINDOW` in the script (1 Oct 2025 – 30 Sep 2026).

What each file contains, which CQs it serves, and what we noticed in the data are in [`information_gathering.md`](information_gathering.md).

## Files in `raw/`

| File | Source | What | License |
|---|---|---|---|
| `osm_hiking_routes.json` | OpenStreetMap (Overpass) | hiking route relations, with their members | ODbL |
| `osm_route_geometry.json` | OpenStreetMap | the routes (network rwn/nwn/iwn) and their stages, with geometry | ODbL |
| `osm_restaurants_huts.json` | OpenStreetMap | restaurants, mountain huts, bivouacs (`wilderness_hut`, `shelter_type=basic_hut`) | ODbL |
| `osm_malghe_agriturismi.json` | OpenStreetMap | features named "Malga …", farm shops, agriturismi | ODbL |
| `osm_peaks_passes.json` | OpenStreetMap | peaks, saddles, mountain passes | ODbL |
| `osm_via_ferrata.json` | OpenStreetMap | via ferrata ways and relations, with geometry | ODbL |
| `osm_lakes_viewpoints.json` | OpenStreetMap | water bodies tagged `water=lake`, `reservoir` or `pond` or with no `water=*` tag, viewpoints | ODbL |
| `osm_parking.json` | OpenStreetMap | parking areas | ODbL |
| `osm_transport.json` | OpenStreetMap | railway stations, aerialway stations and lines | ODbL |
| `osm_municipality_boundaries.json` | OpenStreetMap | municipality boundaries (admin_level 8), with geometry | ODbL |
| `osm_valley_boundaries.json` | OpenStreetMap | Comunità di Valle boundaries (admin_level 7), with geometry | ODbL |
| `osm_places.json` | OpenStreetMap | town and village centres | ODbL |
| `sat_sentieri.kml.zip` | SAT, https://sentieri.sat.tn.it/download/ | SAT trail catalogue with track geometry | ODbL / DbCL |
| `meteotrentino_stations.xml` | Meteotrentino `listaStazioni` | weather stations (only to test the UTM conversion) | CC-BY |
| `meteotrentino_snow_fields.xml` | Meteotrentino `listaCampiNeve` | snow observation fields | CC-BY |
| `meteotrentino_snow_history.csv` | Meteotrentino `rilieviNeveDiUnGiornoCsv` | daily snow observations in the window | CC-BY |
| `openmeteo_observations.json` | Open-Meteo Historical Weather API | daily observed weather at each active station (no longer used) | CC BY 4.0 |
| `weather_points.json` | built by the script (2.5 km grid + Meteotrentino snow fields; elevation from the Open-Meteo elevation API) | the 1051 Weather Points: 996 model points, 55 snow fields | CC BY 4.0 / CC-BY |
| `openmeteo_weather_points.json` | Open-Meteo Historical Weather API | daily weather at the 1051 Weather Points | CC BY 4.0 |
| `openmeteo_weather_codes.json` | Open-Meteo Historical Forecast API | daily weather code at the 234 Weather Points within 2 km of a via ferrata | CC BY 4.0 |
| `pat_agritur_attivi.xls` | Open Data Trentino "Agritur attivi", version of 26/03/2024 (Internet Archive copy, the original is no longer online) | official list of the agriturismi | CC BY 4.0 |
| `gtfs_extraurbano.zip`, `gtfs_urbano.zip` | Trentino Trasporti (dati.trentino.it) | bus/rail stops, lines and timetables (GTFS) | CC-BY |
| `osrm_car_journeys.json` | OSRM demo server (router.project-osrm.org, OpenStreetMap roads) | driving time (s) and distance (m) from the centre of each municipality to each parking within 1 km of a via ferrata | ODbL (OSM data) |

## Changes of 14 December

- **Added the weather at the Weather Points:** `weather_points.json`, `openmeteo_weather_points.json` and `openmeteo_weather_codes.json`, 365 days for every point, no missing value. `openmeteo_observations.json` (113 stations) is no longer used; of `meteotrentino_stations.xml` only the coordinates are, to test the UTM conversion in Phase 2.
- **Added `pat_agritur_attivi.xls`**, the official list of the agriturismi: OSM is now only the fallback.

## Changes of 2 December

- **Added `osm_route_geometry.json`:** `osm_hiking_routes.json` has only the ids of the member ways (`out center`), so the shape, start and end of a Route were missing. This file holds the 146 routes and their stages with `out geom`; the old file stays for `composedOf` and the trails.
- **Added `osrm_car_journeys.json`** for CQ9 ("which via ferratas can I reach in less than X minutes by car from municipality Y?"): from every municipality to the parkings within 1 km of a via ferrata (OSM + SAT EEA vertices). The distance that counts as "near the start" (`isNear`) is fixed in Phase 4 and is at most 1 km, so the file holds all the journeys it can need. Downloaded in blocks of 20 × 180, one request per second, as the demo server asks.
- **Changed `osm_lakes_viewpoints.json`:** the query took only `water=lake`, so lakes tagged otherwise were missing, for example "Lac de l'Ivano" and "Laghetti di Lastè", which have no `water=*` tag. It now also takes `water=reservoir`, `water=pond` and the water bodies with no `water=*` tag: 254 `lake`, 291 `reservoir`, 225 `pond`, 854 without the tag, 939 viewpoints. Phase 2 decides which of them are lakes. `pond` is there for Lago di Ledro, which OSM tags `natural=water` + `water=pond` (relation 1400447, checked on the OSM API on 02/12): a lake of more than 2 km² tagged as a pond.

## Changes after the team decisions of 22 and 26 November

- **Removed:** `openmeteo_forecasts.json` (Weather Forecast dropped on 22/11), `osm_admin_areas.json` (replaced by the two boundary files, which also carry `ref:ISTAT`).
- **Changed:** `osm_hiking_routes.json` now keeps the relation members (needed for `composedOf`); `osm_restaurants_huts.json` adds `amenity=shelter` + `shelter_type=basic_hut` (Bivouac); `osm_malghe_agriturismi.json` adds `shop=farm`.
- **Not collected:** a terrain model (DEM); the team decided on 27/11 that `osmAscent` is enough.
