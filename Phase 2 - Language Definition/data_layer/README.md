# Language Definition (Phase 2) – data layer

`clean_data.py` reads the raw files collected in Phase 1 (`Phase 1 - Purpose Definition/information_gathering/raw/`) and writes the cleaned datasets in `cleaned/`. This is the data-layer activity of Language Definition (L17 slides 18, 41, 42):

- **data cleaning**: the fields are renamed to the language terms, datatypes and units are standardised, missing values are handled;
- **dataset filtering**: elements and fields that no concept covers are removed.

```bash
python3 clean_data.py   # Python >= 3.9, standard library only; rewrites cleaned/ and cleaned/cleaning_report.txt
```

The column names are the terms of `Phase 2 - Language Definition/Terms alignment.xlsx` (Language Resource Table of 27/11). Every column of every file is one of those terms. A relation is written with its term (`crosses`, `startsAt`, `isInMountainGroup`, `observedAt`, `composedOf`) and holds the key of the linked entity.

**Not done here** (Entity Definition, Phase 4): links that need a computation between datasets, such as `passesNear`, `hasWeatherPoint`, `locatedIn`, `isInValley`, `connectsTo`, junctions between trails, the trails a route is made of when OSM lists only ways, car and public transport journeys, and merging the same place found in two sources (for example a GTFS rail stop and the OSM station). The only exception is the via ferratas, where the team chose one main source: OSM via ferratas already in SAT are filtered out (see below).

## Units

| Quantity | Unit | Columns |
|---|---|---|
| length | metres, map (planimetric) length | `length` |
| altitude, ascent | metres | `minAltitude`, `maxAltitude`, `elevation`, `osmAscent`, `elevationGain` |
| duration | minutes | `durationOutbound`, `durationReturn`, `totalDuration`, `travelTime` |
| weather observations | written in the `unit` column of each row: snow in `cm`, precipitation in `mm`, wind in `km/h` | `value`, `unit` |
| coordinates | WGS84 degrees | `latitude`, `longitude`; geometries are WKT with `lon lat` order |

An empty cell means the value is unknown. Booleans are `True`/`False`.

How the units were checked (numbers in `cleaned/cleaning_report.txt`):

- **Lengths are map lengths everywhere:** SAT `lun_planim`, OSM `distance`, lengths computed on OSM geometries. SAT also has `lun_inclin` (length along the slope, a few % longer), not used, so that SAT and OSM lengths can be compared.
- **SAT `lun_planim` (m) against the track:** the length measured on the track geometry agrees for 1080 of 1080 trails (within 15% or 200 m); the script stops if more than 1% disagree.
- **OSM `distance` (km) against the SAT length (m):** for every SAT trail with an OSM relation, the OSM distance converted to metres is divided by the SAT length: median 1.032, 99% of 1059 pairs within 0.7–1.4; the script stops if the median is not between 0.9 and 1.1.
- **OSM `ascent` (m):** at least 0.8 × (`maxAltitude − minAltitude`) of the same SAT trail for 89% of 1034 trails.
- **SAT lengths:** the inclined length is never shorter than the planimetric one.
- **SAT track direction:** on 25 trails with more than 400 m of difference, the first point of the track matches `quota_iniz` and the last `quota_fine` (checked once with the Open-Meteo elevation API, 25 of 25).
- **UTM → WGS84:** the conversion is tested on the 208 Meteotrentino stations, which have both; the script stops if the median error is above 20 m.
- **Open-Meteo:** the script stops if a variable is not in the expected unit (`snow_depth_max` must be in m, it is converted to cm).

## Datasets

The numbers come from `cleaned/cleaning_report.txt` (run of 28 Nov 2026).

### Trails – `trails.csv` (1080), `trail_points.csv` (1927), `mountain_groups.csv` (95)
**Source:** `sat_sentieri.kml.zip`, `osm_hiking_routes.json`, `osm_municipality_boundaries.json`. **Function:** `clean_trails`.

| Raw field | Term | Cleaning |
|---|---|---|
| `numero` | `satCode` | unchanged (key) |
| OSM relation with `reg_ref` = `numero` | `osmId` | all matching relations, `;`-separated (1078 of 1080 trails) |
| `denominaz` | `name` | HTML entities decoded; empty for 689 trails (unknown) |
| `difficolta` | `difficulty` | unchanged (T, E, EE, EEA-F/PD/D/MD) |
| `t_andata`, `t_ritorno` | `durationOutbound`, `durationReturn` | `hh:mm` → minutes; `00:00` (5 trails: E490, O505, O505A, O675, O685) → empty |
| `lun_planim` | `length` | metres (map length) |
| OSM `ascent` | `osmAscent` | metres (1034 trails) |
| `quota_min`, `quota_max` | `minAltitude`, `maxAltitude` | metres |
| `gr_mont` | `isInMountainGroup` | unchanged (name of the mountain group) |
| `comuni_toc` | `crosses` | one name per municipality, written as in OSM (`;`-separated); see below |
| track start / end, `loc_inizio` / `loc_fine`, `quota_iniz` / `quota_fine` | `startsAt`, `endsAt` → `trail_points.csv` | a trail point per position (same position within ~1 m = same point); name and elevation from SAT |
| track | `geometry` | WKT `LINESTRING` |

- **Duplicates:** E731 appears twice with identical data, one copy kept; E396 appears with two different tracks (3110 m and 4230 m), the one closest to the OSM distance (3250 m) is kept.
- **Municipality names:** SAT and OSM write them differently (`MALÈ` / `Malé`, `VIGNOLA-FALESINA` / `Vignola Falesina`, `CANAZEI-CIANACEI` / `Canazei`, `LUSERNA-LUSÉRN` / `Lusérn - Luserna`). They are compared without accents, with `-` equal to a space, on `name`, `name:it` and each part of a bilingual name. `FAEDO` (8 trails) became part of San Michele all'Adige in 2020; the village node of Faedo lies inside the San Michele boundary. All names match.
- **Trail points:** 3 positions have different names in different trails; the most frequent is kept. The names are not yet split into huts, passes, parkings… (Phase 4, decision of 26/11).
- **Filtered out:** `competenza`, `lun_inclin`.

### Routes – `routes.csv` (146)
**Source:** `osm_hiking_routes.json`. **Function:** `clean_routes`.

Routes are the relations with `network` rwn, nwn or iwn, including the 30 without `ref`. Terms: `osmId`, `name`, `length` (OSM `distance`, km → m), `totalDuration` (OSM `duration`, minutes), `elevationGain` (OSM `ascent`, m), `composedOf` (member relations). The OSM tags `ref` and `network` are not terms and are not kept.

- Only 21 routes have `distance`, 1 `duration`, 14 `ascent`; most routes list ways, not trail relations, so `composedOf` is filled for 2. The trails of a route are found in Phase 4 from the ways.
- Two long-distance paths have the length of the whole path, not of the part in Trentino: Traumpfad München-Venedig (550 km) and Sentiero della Pace (520 km).
- **Filtered out:** 1076 relations that are SAT trails, 436 local relations that match no SAT trail (lwn 404, none 30, local 2).

### Via ferratas – `via_ferratas.csv` (117)
**Source:** `sat_sentieri.kml.zip` (main), `osm_via_ferrata.json`. **Function:** `clean_via_ferratas`.

Team decision of 27/11: the SAT EEA segments are the main source (71 named via ferratas against 62 named in OSM, and SAT has altitude, mountain group and grade); the via ferratas that are only in OSM are added.

| Term | SAT rows (72) | OSM-only rows (45) |
|---|---|---|
| `satCode` | `numero` (key) | empty |
| `osmId` | OSM via ferratas within 100 m (`;`-separated) | relation, otherwise the first way (key) |
| `name` | `denominaz` | OSM `name` (11 unnamed) |
| `viaFerrataScale` | SAT grade F, PD, D or MD (`difficolta` without `EEA-`) | OSM `via_ferrata_scale` converted to the SAT grade, see below |
| `length` | `lun_planim` (m) | computed on the geometry (m) |
| `minAltitude`, `maxAltitude` | `quota_min`, `quota_max` (m) | empty (not in OSM) |
| `isInMountainGroup` | `gr_mont` | empty (spatial join in Phase 4) |
| `durationOutbound` | `t_andata` (minutes) | empty |
| `source`, `geometry` | `SAT`, track | `OSM`, ways |

The key is `satCode` for the SAT rows and `osmId` for the OSM-only rows (as Agriturismo uses `odtId`, otherwise the OSM id).

- **OSM pieces:** a via ferrata is split into several OSM ways. The 11 relations keep their ways; the 129 ways outside a relation are grouped by name, or, when unnamed, by shared end points: 114 OSM via ferratas in all, every piece kept (team decision of 27/11).
- **Same via ferrata in both:** an OSM via ferrata with a vertex within 100 m of a SAT EEA track is the same via ferrata. 69 OSM via ferratas match one of 50 SAT segments: they are not added, and their ids go into `osmId` of the SAT row. 45 are only in OSM (34 named) and are added.
- **Grade of the OSM-only rows:** the OSM wiki (`Key:via_ferrata_scale`) gives the Italian grades 0 F, 1 PD, 2 PD, 3 D, 4 TD, 5 ED, 6 ED. SAT has F / PD / D / MD, so 0 → F, 1–2 → PD, 3 → D, 4–6 → MD (TD and ED are mapped to the top SAT grade; `+`/`-` are ignored). 30 of the 45 have a scale; 15 have no grade. The original OSM number is not kept.
- **Long SAT segments:** some EEA segments are long equipped alpine paths rather than classic via ferratas, for example O500 "Sentiero alpinistico attrezzato delle Cime" (50.9 km, 22 h 15 min) and O336 "Via ferrata alpinistica Claudio Costanzi" (18 km). The lengths are right (they match the tracks), but they matter for CQ10 ("longest via ferrata").
- The SAT EEA segments stay also in `trails.csv`, because they are trails of the SAT catalogue.

### Points of interest – one file per class
**Source:** `osm_restaurants_huts.json`, `osm_malghe_agriturismi.json`, `osm_peaks_passes.json`, `osm_lakes_viewpoints.json`, `osm_parking.json`. **Function:** `clean_pois`.

Common terms: `placeId` (`osm:<type>/<id>`), `osmId`, `name`, `latitude`, `longitude`, `elevation` (OSM `ele`, m).

| File | Rows | Rule | Extra terms |
|---|---|---|---|
| `malghe.csv` | 159 | name starts with "Malga" and it is a restaurant, café, hut, bivouac or farm shop | `servesFood`, `openingHours` |
| `mountain_huts.csv` | 185 | `tourism=alpine_hut` (also when it has `amenity=restaurant`) | `openingHours` |
| `bivouacs.csv` | 157 | `tourism=wilderness_hut` or `amenity=shelter` + `shelter_type=basic_hut` | `capacity`, `isFreeAccess` (from `fee`) |
| `agriturismi.csv` | 41 | `guest_house=agritourism` or `agritourism` | `servesFood`, `openingHours` |
| `restaurants.csv` | 1378 | `amenity=restaurant`, not one of the above | `cuisine`, `servesFood`, `openingHours` |
| `peaks.csv` | 1981 | `natural=peak` | |
| `mountain_passes.csv` | 732 | `natural=saddle` or `mountain_pass=yes` | |
| `lakes.csv` | 254 | `natural=water` + `water=lake` | |
| `viewpoints.csv` | 939 | `tourism=viewpoint` | |
| `parkings.csv` | 10857 | `amenity=parking`, all (team decision of 27/11) | `capacity`, `fee` |

- The food and shelter classes are exclusive: each element goes to one of them only, in the order of the table (Malga first). Peaks and viewpoints are not: 6 summits are tagged in OSM as both (for example Piz Galin, Cima Celva) and appear in both files with the same `placeId`.
- `servesFood` is `True` for restaurants and cafés, `False` for bivouacs, empty when unknown.
- **Parkings:** public, private (1927) and customer (1757) parkings stay together, without an `access` term (team decision of 28/11).
- **Filtered out:** 947 elements named "Malga" that are buildings (520), place names (253), tourism objects such as signposts (92), others (82); 45 farm shops not named "Malga". Text capacities ("ca. 20") → empty.

### Public transport – `public_transport_stops.csv` (4027), `cable_car_journeys.csv` (71)
**Source:** `gtfs_extraurbano.zip`, `gtfs_urbano.zip`, `osm_transport.json`. **Function:** `clean_transport`.

Terms: `placeId`, `stopId` (GTFS), `osmId`, `name`, `latitude`, `longitude`, `elevation`, `stopType` (bus stop / train station / cable car station), `operator`, `lines` (GTFS lines stopping there), `openingPeriod`.

- **Bus stops:** 2719 (extraurbano) + 1114 (urbano) GTFS stops served by at least one bus. The 38 stops served only by train or cable car are taken from OSM instead.
- **Filtered out:** 102 extraurbano stops outside the Provincia di Trento (for example Salorno and Egna in South Tyrol, Falcade and Primolano in Veneto), because all the other sources are limited to the province. The test is point-in-polygon on the 16 Comunità di Valle boundaries.
- **Train stations:** 71 OSM `railway=station`/`halt`.
- **Cable car stations:** for each end of the 71 gondola and cable car lines, the nearest OSM `aerialway=station` within 50 m: 123 stations (13 ends have none). The other 459 aerialway stations serve ski lifts and are filtered out.
- **Cable car journeys:** one per line, with `osmId`, `name`, `travelTime` (OSM `aerialway:duration`, minutes: `7.5`, `6:10` = 6 min 10 s; 50 of 71), `length` (m, from the geometry), `openingPeriod`. `from` and `to` (the stations at the two ends) are linked in Phase 4 from the line geometry in `raw/`.

### Municipalities and valleys – `municipalities.csv` (166), `valleys.csv` (16)
**Source:** `osm_municipality_boundaries.json`, `osm_valley_boundaries.json`, `osm_places.json`. **Function:** `clean_areas`.

Terms: `name` (key, as in OSM), `osmId`, `latitude`/`longitude` of the centre (the `admin_centre` node for 165, the middle of the bounding box for 1). The ISTAT code (`ref:ISTAT`, in OSM for all 166) is not a term and is not kept. Valleys are the 16 Comunità di Valle (`name`, `osmId`). Which valley a municipality is in is Phase 4 (spatial join on the boundaries).

### Weather – `weather_points.csv` (55), `weather_observations_snow.csv` (6185)
**Source:** `meteotrentino_snow_fields.xml`, `meteotrentino_snow_history.csv` (and `meteotrentino_stations.xml` for the UTM test). **Function:** `clean_snow`.

- **Weather points:** the 55 snow fields, with `pointId` (= `snowFieldCode`), `latitude`/`longitude` converted from UTM 32N (the labels `utmlat`/`utmlon` are swapped in the source), `elevation`, `kind` = "snow field", `snowFieldName`. The 1007 model points are still missing.
- **Snow observations:** one row per field, day and variable, with the terms of the table: `observedAt` (the `pointId` of the snow field), `date` (ISO), `observationType`, `value`, `unit`, `source`. Two variables: `snow depth` (from `HSnum`, cm; 3594 rows) and `new snow` (from `HNnum`, cm; 2591 rows). When `HN` is `///` or empty (1003 field-days) fresh snow was not observed and there is no `new snow` row. Where `HN` is `999` (65 rows) Meteotrentino publishes `HNnum` = 1; the published `HNnum` is kept.
- **Filtered out:** 95 rows of field 10AG, which is not in the field list and has no coordinates. On 19 field-days with more than one observation the latest of the day is kept.
- Shape: one row per point, day and variable, as Weather Observation is defined in the terms table (`observationType`, `value`, `unit`; key = point + date + type, as in Identifying attributes). Team decision of 29/11, replacing the one-row-per-day shape of 27/11.

### Open-Meteo – not cleaned yet
`clean_openmeteo()` is ready but not run: it waits for the Weather Points. It writes the same shape as the snow observations, with the variables used by the CQs as `observationType`: `precipitation` (mm), `rain` (mm), `snowfall` (cm), `snow depth` (m → cm), `weather code` (WMO code), `cloud cover` (%), `maximum wind gust` (km/h). Temperature and mean wind are dropped. Tested on the provisional station file: 288,715 rows (113 stations × 365 days × 7 variables), snow depth 0–166 cm, gusts 7–110 km/h.
