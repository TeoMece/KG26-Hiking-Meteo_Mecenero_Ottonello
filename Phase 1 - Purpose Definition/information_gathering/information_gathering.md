# Information Gathering – resources, fields and CQ coverage

This document describes the resources in `raw/`. For each one it gives what it contains, which **original** fields matter for the CQs in `Context Questions and Scenarios Definitions.xlsx`, and what we noticed in the data.
Field names are kept as the sources give them. Renaming them to the language terms, fixing datatypes and filtering are Phase 2 (`Phase 2 - Language Definition/data_layer/`).

Downloaded with `download_data.py` on 20 Nov 2026; the files changed after the team decisions of 22 and 26 November were downloaded again on 27 Nov 2026, the routes, lakes and car journeys on 2 Dec, the weather at the Weather Points and the list of the agriturismi on 14 Dec (see `README.md`). Weather and snow cover 1 Oct 2025 – 30 Sep 2026.

**In short**
- 24 raw files from 7 sources: SAT, OpenStreetMap, Meteotrentino, Open-Meteo, Trentino Trasporti, Open Data Trentino, OSRM.
- Against the current CQs (CQ1–CQ40), 30 can be answered with these data and 10 only in part (updated on 15 Dec, with the links of Phase 4). See section 2.
- Section 3 lists the data problems found; they are handled in Phase 2. Section 4 lists the decisions taken.

**Contents:** 1. Resources · 2. CQ coverage · 3. Data problems (handled in Phase 2) · 4. Decisions

## 1. Resources

### SAT trail catalogue – `sat_sentieri.kml.zip`

- **Content:** 1082 trail segments (KML `Placemark`) with 1080 distinct codes. Each segment is a `LineString` in WGS84 (lon, lat), without altitude. The track starts at `loc_inizio` (checked on 25 trails against a terrain model).
- **Fields:**
  - `numero`: code; prefix E (554) or O (528)
  - `denominaz`: name; empty for 690
  - `difficolta`: T 35, E 784, EE 191, EEA-F 19, EEA-PD 23, EEA-D 26, EEA-MD 4
  - `loc_inizio`, `loc_fine`: start and end place, as text
  - `quota_iniz`, `quota_fine`, `quota_min`, `quota_max`: altitude in metres
  - `lun_planim`, `lun_inclin`: length in metres, planimetric and inclined
  - `t_andata`, `t_ritorno`: walking time out and back, as `hh:mm`
  - `gr_mont`: mountain group (95 different values; 29 of them are two or three groups separated by a comma, the groups are 66)
  - `comuni_toc`: the municipalities the trail crosses, comma-separated
  - `competenza`: the SAT section in charge
- **Via ferratas:** the 72 segments with `difficolta` EEA-*. 71 of them have a name, and 66 of the names start with "VIA FERRATA".
- **Elevation gain:** there is no field for it.

### OpenStreetMap (Overpass API, area = Provincia di Trento, `ref:ISTAT=022`)

Every element has its OSM id, its tags and a point (`center`, or the node itself). The via ferrata, aerialway and boundary files also have the full geometry; the hiking routes also have their members.

| File | Elements | Relevant tags (how many elements have them) |
|---|---|---|
| `osm_hiking_routes.json` | 1658 `route=hiking` relations, with members | `reg_ref` (SAT code) 1083, `ascent` 1146, `distance` (km) 1193; `network`: lwn 1480, rwn 86, nwn 51, iwn 9, local 2, none 30 |
| `osm_restaurants_huts.json` | 1438 restaurants, 231 `alpine_hut`, 128 `wilderness_hut`, 78 `amenity=shelter` + `shelter_type=basic_hut` | `opening_hours`: restaurants 316, huts 38, bivouacs 3; `ele`: huts 169, wilderness huts 52 |
| `osm_malghe_agriturismi.json` | 1105 features named "Malga …", 47 `shop=farm`, 41 tagged as agritourism (1190 elements in all) | the malghe include buildings, place names and signposts, not only food places |
| `osm_peaks_passes.json` | 1981 peaks, 732 saddles and passes | peaks: `name` 1772, `ele` 1877; passes: `name` 640, `ele` 663 |
| `osm_via_ferrata.json` | 157 `highway=via_ferrata` ways, 11 relations | ways: `name` 77, `via_ferrata_scale` 105 |
| `osm_route_geometry.json` | 151 relations: the routes (network rwn, nwn, iwn) and their stages, with geometry | – |
| `osm_lakes_viewpoints.json` | 1624 water bodies, 939 viewpoints | `water`: lake 254, reservoir 291, pond 225, not set 854; water bodies: `name` 382 |
| `osm_parking.json` | 10857 parking areas | `access`: not set 4167, yes 2768, private 1927, customers 1757 |
| `osm_transport.json` | 54 railway stations, 17 halts, 582 aerialway stations, 208 aerialway lines (137 chair lifts, 56 gondolas, 15 cable cars) | `name`, `aerialway`, `aerialway:duration` (50 of the 71 gondolas and cable cars) |
| `osm_municipality_boundaries.json` | 166 municipalities (`admin_level=8`) with boundaries | `name`, `name:it`, `ref:ISTAT` (all 166), `admin_centre` member (165) |
| `osm_valley_boundaries.json` | 16 Comunità di Valle (`admin_level=7`) with boundaries | `name` |
| `osm_places.json` | 404 settlements (1 city, 6 towns, 397 villages) | `name`; the node is the centre of the settlement |

### Meteotrentino

- `meteotrentino_stations.xml`: 208 weather stations, of which 113 are active (no `fine` date). Fields: `codice`, `nome`, `quota`, `latitudine`, `longitudine`, `est`, `north`, `inizio`, `fine`. Since 22/11 the stations are not used for the weather (decision D4): the file is used only to test the UTM conversion.
- `meteotrentino_snow_fields.xml`: 55 snow observation fields. Fields: `codice`, `nome`, `quota`, `utmlat`, `utmlon` (UTM, metres).
- `meteotrentino_snow_history.csv`: 3709 daily observations from 37 fields.
  - **By month:** Oct 33, Nov 175, Dec 731, Jan 829, Feb 761, Mar 767, Apr 260, May 33, Jun–Sep about 30 each. From June to August only Malga Bissina (1780 m) reports, apart from one row from Canazei in June.
  - **Fields for the CQs:** `codice_campo`, `DataRilievo`, `Altitudine`, `HS` (snow depth, cm), `HN` (fresh snow, cm), `HSnum`, `HNnum`, `LatUTM`, `LongUTM`. The other columns use the AINEVA observation code.

### Open-Meteo

- `weather_points.json`: the 1051 Weather Points, 996 model points (nodes of a 2.5 km grid inside the province) and the 55 snow fields of Meteotrentino, with the elevation.
- `openmeteo_weather_points.json`, from the Historical Weather API (model reanalysis, not station measurements): daily values at the 1051 Weather Points, 365 days, no null values.
  - `precipitation_sum`, `rain_sum` (mm), `snowfall_sum` (cm), `snow_depth_max` (m)
  - `cloud_cover_mean` (%), `wind_speed_10m_max`, `wind_gusts_10m_max` (km/h)
  - `temperature_2m_max`, `temperature_2m_min` (°C)
- `openmeteo_weather_codes.json`, from the Historical Forecast API: daily `weather_code` (WMO) at the 234 Weather Points within 2 km of a via ferrata (thunderstorms, CQ8).
- `openmeteo_observations.json`: the same variables at the 113 active Meteotrentino stations. No longer used.
- The forecasts (Historical Forecast API) were removed on 22/11, together with the EType Weather Forecast.

### Trentino Trasporti GTFS

| File | Stops | Routes | Calendar |
|---|---|---|---|
| `gtfs_extraurbano.zip` | 2857 | 121: 120 bus, 1 rail (R35 Trento – Malè – Mezzana) | 10 Sep 2026 – 25 Jun 2027 |
| `gtfs_urbano.zip` | 1116 | 44: 43 bus, 1 cable car (Funivia Trento – Sardagna, `route_type` 5) | 10 Sep 2026 – 8 Jun 2027 |

Both feeds contain `stops`, `routes`, `trips`, `stop_times`, `calendar`, `calendar_dates`, `shapes` and `transfers`.

### Open Data Trentino – `pat_agritur_attivi.xls`

Official list of the agriturismi ("Agritur attivi"), version of 26/03/2024, from the Internet Archive because the original page is no longer online. 503 active farms, 205 of which serve meals to passers-by. The altitude is not reliable. OSM (41 agriturismi) is the fallback.

### OSRM – `osrm_car_journeys.json`

Driving time (s) and distance (m) from the centre of the 166 municipalities to the 1037 parkings within 1 km of a via ferrata (CQ9).

### Not available or not collected

- **Terrain model (DEM):** not collected; the team decided on 27/11 that the OSM `ascent` is enough for the elevation gain.
- **Train timetables** other than the Trento – Malè railway: not in the GTFS feeds.

## 2. CQ coverage

The CQs are those of `Context Questions and Scenarios Definitions.xlsx` (version of 22/11, with "on day D" instead of "today" and no forecasts).

Legend:
- ✅ answerable with the data in `raw/`, sometimes with a spatial join (distance, intersection) in Phase 4;
- ⚠️ answerable only in part, or only after a decision of the team;
- ❌ not answerable as the CQ is written.

| CQ | Data | Status | Note |
|---|---|---|---|
| CQ1 | SAT geometry; OSM peaks, restaurants, huts | ✅ | spatial |
| CQ2 | SAT `comuni_toc`, `t_andata` + `t_ritorno` | ✅ | |
| CQ3 | SAT `quota_max`; valleys | ✅ | spatial |
| CQ4 | SAT `difficolta`; OSM `ascent` | ✅ | `ascent` for 1034 of the 1080 SAT trails, 19 of them impossible and left out in Phase 2 |
| CQ5 | valleys; weather `rain_sum` | ✅ | at the Weather Point of the trail |
| CQ6 | valleys; weather `cloud_cover_mean` | ✅ | |
| CQ7 | SAT EEA `gr_mont`; OSM via ferratas | ✅ | for the 45 OSM-only via ferratas, mountain group by a spatial join |
| CQ8 | SAT EEA `quota_max`; weather `weather_code`, `wind_gusts_10m_max` | ⚠️ | altitude missing for the 45 OSM-only via ferratas |
| CQ9 | OSRM driving times; parkings | ✅ | 33 of the 117 via ferratas have a parking within 500 m of the start |
| CQ10 | via ferrata length; mountain group | ✅ | some SAT EEA segments are long equipped paths (O500, 50.9 km) |
| CQ11 | SAT EEA `quota_max` | ⚠️ | altitude missing for the 45 OSM-only via ferratas |
| CQ12 | SAT geometry; via ferrata geometry | ✅ | spatial |
| CQ13 | SAT `difficolta`, OSM `via_ferrata_scale` converted to the SAT grade; municipalities | ✅ | grade missing for 15 OSM-only via ferratas |
| CQ14 | via ferratas; snow | ✅ | at the Weather Point of the via ferrata |
| CQ15 | OSM peaks `ele`; SAT `gr_mont`; snow | ✅ | the mountain group of a peak is the one of the nearest trail |
| CQ16 | routes; weather `snowfall_sum` | ⚠️ | only the 91 routes of 146 made of SAT trails: the others have no trail to read it from |
| CQ17 | places with altitude; weather | ✅ | |
| CQ18 | routes | ⚠️ | `totalDuration` on 10 routes of 146: 1 from OSM, 9 from their SAT trails |
| CQ19 | routes | ⚠️ | `elevationGain` on 16 routes of 146: 14 from OSM, 2 from their SAT trails |
| CQ20 | routes; lakes, viewpoints; weather | ⚠️ | only the 91 routes of 146 made of SAT trails: the others have no trail to read it from |
| CQ21 | SAT `quota_max`; OSM peaks | ⚠️ | only the 91 routes of 146 made of SAT trails: the others have no trail to read it from |
| CQ22 | OSM parking, huts; SAT start point | ✅ | spatial |
| CQ23 | SAT `difficolta` = EE (191), `gr_mont` | ✅ | |
| CQ24 | OSM peaks, huts, bivouacs | ✅ | spatial |
| CQ25 | SAT `quota_min`, `quota_max` | ✅ | |
| CQ26 | SAT geometry, `loc_fine`; OSM peaks | ✅ | spatial |
| CQ27 | routes; snow | ⚠️ | only the 91 routes of 146 made of SAT trails: the others have no trail to read it from |
| CQ28 | passes, routes, huts; snow | ⚠️ | only the 91 routes of 146 made of SAT trails: the others have no trail to read it from |
| CQ29 | SAT, OSM huts; snow | ✅ | at the Weather Point of the trail |
| CQ30 | GTFS | ✅ | fastest journey on a Saturday (15 May 2027), computed in Phase 4 |
| CQ31 | SAT start point; municipality centre (`admin_centre`) | ✅ | |
| CQ32 | SAT end point; railway stations | ✅ | |
| CQ33 | GTFS, OSM transport | ⚠️ | journeys by bus and cable car; by train only the nearness of a station |
| CQ34 | GTFS stops and lines; SAT; restaurants | ✅ | few trails end at a restaurant |
| CQ35 | SAT geometry; bivouacs | ✅ | spatial |
| CQ36 | routes; huts | ✅ | multi-day = longer than 30 km (decision of 15/12): 17 routes |
| CQ37 | malghe; valleys | ✅ | spatial |
| CQ38 | official list of the agriturismi, OSM | ✅ | |
| CQ39 | malghe; weather | ✅ | |
| CQ40 | SAT `comuni_toc`; OSM huts | ✅ | |

**Total:** 30 ✅, 10 ⚠️, 0 ❌. On the data of Phase 2 and 4 (15 Dec) every CQ has at least one entity with all the data it needs.

## 3. Data problems (handled in Phase 2)

Nothing has been changed in `raw/`. How each problem is handled is in `Phase 2 - Language Definition/data_layer/README.md`.

- **SAT:** codes E396 and E731 appear twice; 690 empty names; HTML entities (`&quot;`); `t_ritorno` = `00:00` for 5 trails; `comuni_toc` uses old or differently written municipality names (accents, bilingual names, Faedo merged into San Michele all'Adige in 2020); codes carry an E/O prefix, OSM `ref` does not (the link uses `reg_ref`).
- **OSM:** `distance` is a string in km, `ascent` a string in m; most elements named "Malga" are not food places; `opening_hours` is rare; via ferratas are split into many ways; most aerialway stations belong to ski lifts.
- **Meteotrentino snow:** AINEVA codes, `/`, `//` and `///` for missing values; UTM labels swapped (`utmlat`/`LatUTM` hold the easting); field 10AG has no coordinates (95 rows); 19 field-days with more than one observation.
- **Open-Meteo:** `snow_depth_max` is in metres, Meteotrentino `HS` in centimetres.
- **GTFS:** the timetable starts on 10 Sep 2026, so it does not overlap the weather window.
- **Fixed in this folder (27/11):** `osm_peaks_passes.json` and `osm_places.json` had been downloaded without coordinates (`out tags`); the queries now use `out`, and `--summary` reports any OSM element without a position.

## 4. Decisions

Decided on 16/12: `totalDuration` (CQ18) and `elevationGain` (CQ19), which OSM has for 1 and 14 routes of 146, are computed only for the routes made of whole SAT trails (9 and 2 more); the two CQs stay answerable only in part. Only the weather observations that the CQs use go in the graph (`Phase 4 - Entity Definition/prepare_karma.md`).

Decided after the first version of this document: the Weather Points are a 2.5 km grid plus the snow fields; the areas are the 16 Comunità di Valle (EType Valley); Car Journey, Public Transport Journey and Agriturismo are kept; the 16 SAT trails without a name that have one in OSM take it from there (Phase 4).

Decided on 27/11: one Weather Observation per point and day (changed on 29/11: one per point, day and variable); elevation gain from the OSM `ascent` only, no DEM; via ferratas from the SAT EEA segments (72, 71 named) plus the OSM via ferratas not in SAT (45, of which 34 named; OSM has 114 pieces, 62 named, and 50 SAT segments have an OSM via ferrata within 100 m).
