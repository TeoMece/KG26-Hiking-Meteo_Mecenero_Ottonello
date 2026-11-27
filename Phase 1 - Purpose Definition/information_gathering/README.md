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
| `osm_restaurants_huts.json` | OpenStreetMap | restaurants, mountain huts, bivouacs (`wilderness_hut`, `shelter_type=basic_hut`) | ODbL |
| `osm_malghe_agriturismi.json` | OpenStreetMap | features named "Malga …", farm shops, agriturismi | ODbL |
| `osm_peaks_passes.json` | OpenStreetMap | peaks, saddles, mountain passes | ODbL |
| `osm_via_ferrata.json` | OpenStreetMap | via ferrata ways and relations, with geometry | ODbL |
| `osm_lakes_viewpoints.json` | OpenStreetMap | lakes, viewpoints | ODbL |
| `osm_parking.json` | OpenStreetMap | parking areas | ODbL |
| `osm_transport.json` | OpenStreetMap | railway stations, aerialway stations and lines | ODbL |
| `osm_municipality_boundaries.json` | OpenStreetMap | municipality boundaries (admin_level 8), with geometry | ODbL |
| `osm_valley_boundaries.json` | OpenStreetMap | Comunità di Valle boundaries (admin_level 7), with geometry | ODbL |
| `osm_places.json` | OpenStreetMap | town and village centres | ODbL |
| `sat_sentieri.kml.zip` | SAT, https://sentieri.sat.tn.it/download/ | SAT trail catalogue with track geometry | ODbL / DbCL |
| `meteotrentino_stations.xml` | Meteotrentino `listaStazioni` | weather stations (provisional, see below) | CC-BY |
| `meteotrentino_snow_fields.xml` | Meteotrentino `listaCampiNeve` | snow observation fields | CC-BY |
| `meteotrentino_snow_history.csv` | Meteotrentino `rilieviNeveDiUnGiornoCsv` | daily snow observations in the window | CC-BY |
| `openmeteo_observations.json` | Open-Meteo Historical Weather API | daily observed weather at each active station (provisional, see below) | CC BY 4.0 |
| `gtfs_extraurbano.zip`, `gtfs_urbano.zip` | Trentino Trasporti (dati.trentino.it) | bus/rail stops, lines and timetables (GTFS) | CC-BY |

## Changes after the team decisions of 22 and 26 November

- **Removed:** `openmeteo_forecasts.json` (Weather Forecast dropped on 22/11), `osm_admin_areas.json` (replaced by the two boundary files, which also carry `ref:ISTAT`).
- **Changed:** `osm_hiking_routes.json` now keeps the relation members (needed for `composedOf`); `osm_restaurants_huts.json` adds `amenity=shelter` + `shelter_type=basic_hut` (Bivouac); `osm_malghe_agriturismi.json` adds `shop=farm`.
- **Provisional:** `meteotrentino_stations.xml` and `openmeteo_observations.json`. On 22/11 the weather was moved from stations to **Weather Points** (`weather_points.json`, 1007 model points + 55 snow fields), but that file is not in the repository yet. The station data stays until the Weather Points are defined; then Open-Meteo is downloaded at those points.
- **Not available:** the Open Data Trentino list "Agritur attivi" (the showcase page returns 404 and the catalogue search finds only statistics). Agriturismi come from OSM, the fallback in the Purpose Formalization Sheet.
- **Not collected:** a terrain model (DEM); the team decided on 27/11 that `osmAscent` is enough.
