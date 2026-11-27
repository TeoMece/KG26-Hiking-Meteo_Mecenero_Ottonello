# Information Gathering – resources, fields and CQ coverage

This document describes the resources in `raw/`. For each one it gives what it contains, which **original** fields matter for the CQs in `Context Questions and Scenarios Definitions.xlsx`, and what we noticed in the data.
Field names are kept as the sources give them. Renaming them to the language terms, fixing datatypes and filtering are Phase 2 (`Phase 2 - Language Definition/data_layer/`).

Downloaded with `download_data.py` on 20 Nov 2026; the files changed after the team decisions of 22 and 26 November were downloaded again on 27 Nov 2026 (see `README.md`). Weather and snow cover 1 Oct 2025 – 30 Sep 2026.

**In short**
- 18 raw files from 5 sources: SAT, OpenStreetMap, Meteotrentino, Open-Meteo, Trentino Trasporti.
- Against the current CQs (CQ1–CQ40), 18 can be answered with these data, 19 only in part, 3 not as they are written (CQ9, CQ30, CQ33). 12 of the partial ones are only waiting for the Weather Points. See section 2.
- Section 3 lists the data problems found; they are handled in Phase 2. Section 4 lists the decisions still open.

**Contents:** 1. Resources · 2. CQ coverage · 3. Data problems (handled in Phase 2) · 4. Open decisions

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
  - `gr_mont`: mountain group (95 groups)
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
| `osm_lakes_viewpoints.json` | 254 lakes, 939 viewpoints | lakes: `name` 160 |
| `osm_parking.json` | 10857 parking areas | `access`: not set 4167, yes 2768, private 1927, customers 1757 |
| `osm_transport.json` | 54 railway stations, 17 halts, 582 aerialway stations, 208 aerialway lines (137 chair lifts, 56 gondolas, 15 cable cars) | `name`, `aerialway`, `aerialway:duration` (50 of the 71 gondolas and cable cars) |
| `osm_municipality_boundaries.json` | 166 municipalities (`admin_level=8`) with boundaries | `name`, `name:it`, `ref:ISTAT` (all 166), `admin_centre` member (165) |
| `osm_valley_boundaries.json` | 16 Comunità di Valle (`admin_level=7`) with boundaries | `name` |
| `osm_places.json` | 404 settlements (1 city, 6 towns, 397 villages) | `name`; the node is the centre of the settlement |

### Meteotrentino

- `meteotrentino_stations.xml`: 208 weather stations, of which 113 are active (no `fine` date). Fields: `codice`, `nome`, `quota`, `latitudine`, `longitudine`, `est`, `north`, `inizio`, `fine`. **Provisional:** since 22/11 the stations are not used for the weather (decision D4); the file stays until the Weather Points are defined, and it is used to test the UTM conversion.
- `meteotrentino_snow_fields.xml`: 55 snow observation fields. Fields: `codice`, `nome`, `quota`, `utmlat`, `utmlon` (UTM, metres).
- `meteotrentino_snow_history.csv`: 3709 daily observations from 37 fields.
  - **By month:** Oct 33, Nov 175, Dec 731, Jan 829, Feb 761, Mar 767, Apr 260, May 33, Jun–Sep about 30 each. From June to August only Malga Bissina (1780 m) reports, apart from one row from Canazei in June.
  - **Fields for the CQs:** `codice_campo`, `DataRilievo`, `Altitudine`, `HS` (snow depth, cm), `HN` (fresh snow, cm), `HSnum`, `HNnum`, `LatUTM`, `LongUTM`. The other columns use the AINEVA observation code.

### Open-Meteo

- `openmeteo_observations.json`, from the Historical Weather API (model reanalysis, not station measurements): daily values at the 113 active Meteotrentino stations, 365 days, no null values. `station_code` is added by the script.
  - `precipitation_sum`, `rain_sum` (mm), `snowfall_sum` (cm), `snow_depth_max` (m)
  - `weather_code` (WMO), `cloud_cover_mean` (%)
  - `wind_speed_10m_max`, `wind_gusts_10m_max` (km/h)
  - `temperature_2m_max`, `temperature_2m_min` (°C)
- **Provisional:** the weather is to be attached to the Weather Points (`weather_points.json`, 1007 model points + 55 snow fields in the Identifying attributes sheet), but that file is not in the repository yet. One year at 1007 points costs about 26,000 weighted API calls, more than the free limit of 10,000 per day, so the download would take about three days.
- The forecasts (Historical Forecast API) were removed on 22/11, together with the EType Weather Forecast.

### Trentino Trasporti GTFS

| File | Stops | Routes | Calendar |
|---|---|---|---|
| `gtfs_extraurbano.zip` | 2857 | 121: 120 bus, 1 rail (R35 Trento – Malè – Mezzana) | 10 Sep 2026 – 25 Jun 2027 |
| `gtfs_urbano.zip` | 1116 | 44: 43 bus, 1 cable car (Funivia Trento – Sardagna, `route_type` 5) | 10 Sep 2026 – 8 Jun 2027 |

Both feeds contain `stops`, `routes`, `trips`, `stop_times`, `calendar`, `calendar_dates`, `shapes` and `transfers`.

### Not available or not collected

- **Agriturismi from Open Data Trentino ("Agritur attivi"):** the showcase page returns 404 and the catalogue search finds only statistics. The fallback is OSM (41 agriturismi).
- **Terrain model (DEM):** not collected; the team decided on 27/11 that the OSM `ascent` is enough for the elevation gain.
- **Weather Points:** see Open-Meteo above.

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
| CQ3 | SAT `quota_max` | ⚠️ | Area is "defined by us": the list of areas does not exist yet |
| CQ4 | SAT `difficolta`; OSM `ascent` | ✅ | `ascent` for 1034 of the 1080 SAT trails |
| CQ5 | valleys; weather | ⚠️ | waits for the Weather Points |
| CQ6 | valleys; weather `cloud_cover_mean` | ⚠️ | waits for the Weather Points |
| CQ7 | SAT EEA `gr_mont`; OSM via ferratas | ✅ | for the 45 OSM-only via ferratas, mountain group by a spatial join |
| CQ8 | SAT EEA `quota_max`; weather `weather_code`, `wind_gusts_10m_max` | ⚠️ | altitude missing for the 45 OSM-only via ferratas; waits for the Weather Points |
| CQ9 | – | ❌ | no driving times: needs OSRM (Car Journey), to decide |
| CQ10 | via ferrata length; mountain group | ✅ | some SAT EEA segments are long equipped paths (O500, 50.9 km) |
| CQ11 | SAT EEA `quota_max` | ⚠️ | altitude missing for the 45 OSM-only via ferratas |
| CQ12 | SAT geometry; via ferrata geometry | ✅ | spatial |
| CQ13 | SAT `difficolta`, OSM `via_ferrata_scale` converted to the SAT grade; municipalities | ✅ | grade missing for 15 OSM-only via ferratas |
| CQ14 | via ferratas; snow | ⚠️ | waits for the Weather Points |
| CQ15 | OSM peaks `ele`; snow | ⚠️ | waits for the Weather Points |
| CQ16 | routes; weather `snowfall_sum` | ⚠️ | waits for the Weather Points |
| CQ17 | places with altitude; weather | ⚠️ | waits for the Weather Points |
| CQ18 | routes | ⚠️ | `duration` on 1 route only: to compute from the trails of the route (Phase 4) |
| CQ19 | routes | ⚠️ | `ascent` on few routes: to compute from the trails of the route |
| CQ20 | routes; lakes, viewpoints; weather | ⚠️ | waits for the Weather Points |
| CQ21 | SAT `quota_max`; OSM peaks | ✅ | spatial |
| CQ22 | OSM parking, huts; SAT start point | ✅ | spatial |
| CQ23 | SAT `difficolta` = EE (191), `gr_mont` | ✅ | |
| CQ24 | OSM peaks, huts, bivouacs | ✅ | spatial |
| CQ25 | SAT `quota_min`, `quota_max` | ✅ | |
| CQ26 | SAT geometry, `loc_fine`; OSM peaks | ✅ | spatial |
| CQ27 | routes; snow | ⚠️ | waits for the Weather Points |
| CQ28 | passes, routes, huts; snow | ⚠️ | waits for the Weather Points |
| CQ29 | SAT, OSM huts; snow | ⚠️ | waits for the Weather Points |
| CQ30 | GTFS | ❌ | needs timetable routing (Public Transport Journey), to decide; the GTFS calendar does not overlap the weather window |
| CQ31 | SAT start point; municipality centre (`admin_centre`) | ✅ | |
| CQ32 | SAT end point; railway stations | ✅ | |
| CQ33 | GTFS, OSM transport | ❌ | meaning of "only" unclear; needs journeys |
| CQ34 | GTFS stops and lines; SAT; restaurants | ⚠️ | "reachable by bus" = a line stopping in Y and near the start; depends on the Public Transport Journey decision |
| CQ35 | SAT geometry; bivouacs | ✅ | spatial |
| CQ36 | routes; huts | ⚠️ | "multi-day" is not tagged: to define |
| CQ37 | malghe; valleys | ✅ | spatial |
| CQ38 | OSM agriturismi | ⚠️ | 41 only; Area not defined yet |
| CQ39 | malghe (`servesFood`); weather | ⚠️ | waits for the Weather Points |
| CQ40 | SAT `comuni_toc`; OSM huts | ✅ | |

**Total:** 18 ✅, 19 ⚠️, 3 ❌.

## 3. Data problems (handled in Phase 2)

Nothing has been changed in `raw/`. How each problem is handled is in `Phase 2 - Language Definition/data_layer/README.md`.

- **SAT:** codes E396 and E731 appear twice; 690 empty names; HTML entities (`&quot;`); `t_ritorno` = `00:00` for 5 trails; `comuni_toc` uses old or differently written municipality names (accents, bilingual names, Faedo merged into San Michele all'Adige in 2020); codes carry an E/O prefix, OSM `ref` does not (the link uses `reg_ref`).
- **OSM:** `distance` is a string in km, `ascent` a string in m; most elements named "Malga" are not food places; `opening_hours` is rare; via ferratas are split into many ways; most aerialway stations belong to ski lifts.
- **Meteotrentino snow:** AINEVA codes, `/`, `//` and `///` for missing values; UTM labels swapped (`utmlat`/`LatUTM` hold the easting); field 10AG has no coordinates (95 rows); 19 field-days with more than one observation.
- **Open-Meteo:** `snow_depth_max` is in metres, Meteotrentino `HS` in centimetres.
- **GTFS:** the timetable starts on 10 Sep 2026, so it does not overlap the weather window.
- **Fixed in this folder (27/11):** `osm_peaks_passes.json` and `osm_places.json` had been downloaded without coordinates (`out tags`); the queries now use `out`, and `--summary` reports any OSM element without a position.

## 4. Open decisions

1. **Weather Points:** source and construction of `weather_points.json`; then the Open-Meteo download at those points (about three days).
2. **Scope:** keep or drop Car Journey (CQ9), Public Transport Journey (CQ30, CQ33, CQ34) and Agriturismo (CQ38).
3. **Areas:** the list of areas and their municipalities (CQ3, CQ38).

Decided on 27/11: one Weather Observation per point and day (about 390,000 rows, variables as columns); elevation gain from the OSM `ascent` only, no DEM; via ferratas from the SAT EEA segments (72, 71 named) plus the OSM via ferratas not in SAT (45, of which 34 named; OSM has 114 pieces, 62 named, and 50 SAT segments have an OSM via ferrata within 100 m).
