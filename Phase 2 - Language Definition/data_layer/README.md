# Language Definition (Phase 2) – data layer

`clean_data.py` reads the raw files collected in Phase 1 (`Phase 1 - Purpose Definition/information_gathering/raw/`) and writes the cleaned datasets in `cleaned/`. This is the data-layer activity of Language Definition (L17 slides 18, 41, 42):

- **data cleaning**: the fields are renamed to the language terms, datatypes and units are standardised, missing values are handled;
- **dataset filtering**: elements and fields that no concept covers are removed.

```bash
python3 clean_data.py   # Python >= 3.9, standard library only; rewrites cleaned/ and cleaned/cleaning_report.txt
```

The column names are the terms of `Phase 2 - Language Definition/Terms alignment.xlsx` (Language Resource Table of 27/11). Every column of every file is one of those terms. A relation is written with its term (`crosses`, `startsAt`, `isInMountainGroup`, `observedAt`, `composedOf`) and holds the key of the linked entity.

**Dataset alignment (Phase 3, L19 slide 29):** there is one file per entity type of the teleology (`Phase 3 - Knowledge Definition/hmkg_teleology.owx`), and every column is a property of that entity type, without the `has_` prefix of the OWL IRIs. The subtype goes in `kind` (`landforms.csv`: peak / mountain pass, and so on). The fields that are not in the teleology are removed.

**Not done here** (Entity Definition, Phase 4): links that need a computation between datasets, such as `passesNear`, `hasWeatherPoint`, `isInValley` of trails, routes and via ferratas (from their geometry, as the teleology notes), `connectsTo`, `accessedBy`, the bus and train journeys (GTFS), and merging the same place found in two sources (for example a GTFS rail stop and the OSM station). There are two exceptions, where one source is the main one: the via ferratas (OSM via ferratas already in SAT are filtered out) and the agriturismi (the official list comes before OSM), see below.

## Units

| Quantity | Unit | Columns |
|---|---|---|
| length | metres, map (planimetric) length | `length` |
| altitude, ascent | metres | `minAltitude`, `maxAltitude`, `elevation`, `osmAscent`, `elevationGain` |
| duration | minutes | `durationOutbound`, `durationReturn`, `totalDuration`, `travelTime` |
| weather observations | written in the `unit` column of each row: snow in `cm`, rain and precipitation in `mm`, wind in `km/h`, cloud cover in `%`, weather code as `WMO code` | `value`, `unit` |
| coordinates | WGS84 degrees | `latitude`, `longitude`; geometries are WKT with `lon lat` order |

An empty cell means the value is unknown.

How the units were checked (numbers in `cleaned/cleaning_report.txt`):

- **Lengths are map lengths everywhere:** SAT `lun_planim`, OSM `distance`, lengths computed on OSM geometries. SAT also has `lun_inclin` (length along the slope, a few % longer), not used, so that SAT and OSM lengths can be compared.
- **SAT `lun_planim` (m) against the track:** the length measured on the track geometry agrees for 1080 of 1080 trails (within 15% or 200 m); the script stops if more than 1% disagree.
- **OSM `distance` (km) against the SAT length (m):** for every SAT trail with an OSM relation, the OSM distance converted to metres is divided by the SAT length: median 1.032, 99% of 1059 pairs within 0.7–1.4; the script stops if the median is not between 0.9 and 1.1.
- **OSM `ascent` (m):** at least 0.8 × (`maxAltitude − minAltitude`) of the same SAT trail for 89% of 1034 trails. On 19 trails it is impossible, lower than the climb from the start to the end (`quota_fine − quota_iniz`, with a tolerance of 20% and 30 m): for example 2 m on E516, which climbs 992 m. There `osmAscent` is left empty, otherwise 12 T and E trails would wrongly be under 200 m of ascent (CQ4).
- **SAT lengths:** the inclined length is never shorter than the planimetric one.
- **SAT track direction:** on 25 trails with more than 400 m of difference, the first point of the track matches `quota_iniz` and the last `quota_fine` (checked once with the Open-Meteo elevation API, 25 of 25).
- **UTM → WGS84:** the conversion is tested on the 208 Meteotrentino stations, which have both; the script stops if the median error is above 20 m.
- **Open-Meteo:** the script stops if a variable is not in the expected unit (`snow_depth_max` must be in m, it is converted to cm).

## Datasets

The numbers come from `cleaned/cleaning_report.txt` (run of 15 Dec 2026).

### Trails – `trails.csv` (1080), `trail_points.csv` (2428), `mountain_groups.csv` (95)
**Source:** `sat_sentieri.kml.zip`, `osm_hiking_routes.json`, `osm_municipality_boundaries.json`. **Function:** `clean_trails`.

| Raw field | Term | Cleaning |
|---|---|---|
| `numero` | `pathId` | `sat:<numero>` (key, as in Identifying attributes) |
| `numero` | `satCode` | unchanged |
| OSM relation with `reg_ref` = `numero` | `osmId` | all matching relations, `;`-separated (1078 of 1080 trails) |
| `denominaz` | `name` | HTML entities decoded; empty for 689 trails (unknown) |
| `difficolta` | `difficulty` | unchanged (T, E, EE, EEA-F/PD/D/MD) |
| `t_andata`, `t_ritorno` | `durationOutbound`, `durationReturn` | `hh:mm` → minutes; `00:00` (5 trails: E490, O505, O505A, O675, O685) → empty |
| `lun_planim` | `length` | metres (map length) |
| OSM `ascent` | `osmAscent` | metres (1015 trails: OSM has it for 1034, 19 values are impossible) |
| `quota_min`, `quota_max` | `minAltitude`, `maxAltitude` | metres |
| `gr_mont` | `isInMountainGroup` | unchanged (name of the mountain group) |
| `comuni_toc` | `crosses` | one name per municipality, written as in OSM (`;`-separated); see below |
| track start / end, `loc_inizio` / `loc_fine`, `quota_iniz` / `quota_fine` | `startsAt`, `endsAt` → `trail_points.csv` | a trail point per position (start / end points closer than 5 m are one point); name and elevation from SAT |
| tracks | `passesThrough` → `trail_points.csv` | the trail points on the track (within 5 m), start and end excluded, in track order; see below |
| track | `geometry` | WKT `LINESTRING` |

- **Duplicates:** E731 appears twice with identical data, one copy kept; E396 appears with two different tracks (3110 m and 4230 m), the one closest to the OSM distance (3250 m) is kept.
- **Municipality names:** SAT and OSM write them differently (`MALÈ` / `Malé`, `VIGNOLA-FALESINA` / `Vignola Falesina`, `CANAZEI-CIANACEI` / `Canazei`, `LUSERNA-LUSÉRN` / `Lusérn - Luserna`). They are compared without accents, with `-` equal to a space, on `name`, `name:it` and each part of a bilingual name. `FAEDO` (8 trails) became part of San Michele all'Adige in 2020; the village node of Faedo lies inside the San Michele boundary. All names match.
- **Trail points and junctions** (`trail_network`; rule of Identifying attributes: SAT track contacts, 5 m snap):
  - **Contacts:** two tracks touch where two of their segments are closer than 5 m. 1607 pairs of tracks touch: 1486 times at a point (a crossing, or a trail starting or ending on another) and 225 times along a shared stretch (up to about 1.2 km, for example O306 / O380). A shared stretch gives two contacts: where the tracks join and where they part.
  - **Trail points:** the start / end points and the contacts closer than 5 m are one trail point, with the position of the start / end point used by most trails, otherwise the mean of the contacts (the widest group is 5.7 m). The id is `tp:<latitude>,<longitude>` with 5 decimals of the written coordinates. 2428 trail points: 1909 start / end points of the SAT trails, 375 junctions in the middle of the SAT tracks, 82 start / end points of the OSM-only via ferratas and 62 of the routes (see Via ferratas and Routes).
  - **`kind`:** `named point` for the start / end of a trail, via ferrata or route, `junction` where two or more trails or via ferratas meet, both when both hold: `named point` 732, `junction;named point` 1327, `junction` 369. A route is made of trails, so it adds no path of its own. An OSM via ferrata that passes within 5 m of a trail point also counts as a path that meets there (for example the "Variante prima" of the Crepa Neigra, which starts on the main via ferrata).
  - **Merged start / end points:** the 2160 track ends give 1926 positions (same position within ~1 m). 17 pairs of them are closer than 5 m and are merged into one point (the one used by more trails), which leaves 1909. 16 of the 17 pairs have the same SAT name and elevation. At Storo (O444 / O467) the same position has two SAT names, "STORO - Piane" (388 m) and "STORO - ponte della scaletta" (404 m).
  - **Names and elevations:** when SAT gives a point different names in different trails (4 points) the most frequent is kept, and the elevation is the median of the SAT elevations (396 m at Storo). The junctions in the middle of the tracks have no name and no elevation, because the SAT tracks have no elevation and no DEM is used.
  - **`passesThrough`:** 1992 links in 661 of 1080 trails, every trail point within 5 m of the track (at most 4.9 m); 33 of them are ends of a via ferrata (10) or of a route (23) on a SAT track. It lists trail points only. The places of other types along a track, such as a mountain pass or a hut, are linked in Phase 4, when the trail points are matched to the points of interest (decision of 26/11).
  - **Checks:** a separate brute-force script finds 1606 pairs of tracks closer than 4.9 m, and every pair shares a trail point. The distances computed with haversine on the tracks densified every metre confirm the 5 m limit. A second run of the cleaning gives the same files.
- **Filtered out:** `competenza`, `lun_inclin`.

### Routes – `routes.csv` (146)
**Source:** `osm_hiking_routes.json`, `osm_route_geometry.json`. **Function:** `clean_routes`, `path_ends`.

Routes are the relations with `network` rwn, nwn or iwn, including the 30 without `ref`. Terms: `pathId` (`osm:relation/<id>`, key), `osmId`, `name`, `length` (OSM `distance`, km → m), `totalDuration` (OSM `duration`, minutes), `elevationGain` (OSM `ascent`, m), `maxAltitude` (the highest `maxAltitude` of the SAT trails in `composedOf`, m: no DEM, decision of 02/12), `composedOf` (`pathId` of the SAT trails, see below), `startsAt`, `endsAt` and `geometry` (see below). The OSM tags `ref` and `network` are not terms and are not kept.

- Only 21 routes have `distance`, 1 `duration`, 14 `ascent`; 91 have `maxAltitude` (those with `composedOf`).
- **`composedOf`:** OSM lists the ways of a route (or the relations of its stages, whose ways are used), not the SAT trails. A SAT trail is part of a route when at least half of the ways of its OSM relation are also ways of the route. 91 routes have at least one trail (224 links). The rule is approximate: routes that leave Trentino or use paths outside the SAT catalogue are only partly covered. For example, Sentiero di San Vili (64.5 km) → O300 (64.4 km); Alta Via n. 2 (185 km) → 16 trails, 78 km in all. Rule confirmed on 02/12: the weather CQs on routes (CQ16, CQ27, CQ28) and CQ21 (maximum altitude) are answered for these 91 routes.
- Two long-distance paths have the length of the whole path, not of the part in Trentino: Traumpfad München-Venedig (550 km) and Sentiero della Pace (520 km).
- **Filtered out:** 1076 relations that are SAT trails, 436 local relations that match no SAT trail (lwn 404, none 30, local 2).
- **`geometry`:** the member ways of the relation that are the route itself (role empty, `main`, `forward`, `backward`; also those of its stages, which are child relations), joined in member order. The alternatives and the excursions are left out. The whole route is kept, also outside Trentino: about 301,000 points. Its length is the length of those ways (checked to 0.01%), and for the 21 routes with an OSM `distance` it is 0.75–1.18 times that distance (median 1.00).
- **`startsAt` / `endsAt`:** 121 routes are one line with two free ends. A route relation lists its ways from the start, so `startsAt` is the free end that comes first and `endsAt` the other one. 25 routes have more than two free ends (branches or gaps) and get only `startsAt`. Two stages of the Itinerario Garda Brenta list their ways from the arrival: their OSM `from` tag names the end point ("Riva del Garda" = trail point RIVA DEL GARDA), so start and end are swapped. An end outside the province is not a place of the data and stays empty (39 starts, 22 ends, for example Alta Via n. 2 from Bressanone to Feltre). An end within 5 m of a trail point is that trail point (144). Otherwise it is a new trail point without name and elevation (62), and a SAT track within 5 m passes through it. In all, 107 routes have `startsAt`, 99 `endsAt`, 87 both.
- **Direction check:** for the 25 routes whose OSM `from` and `to` tags name places of our data, the start is on the `from` side for all 25.

### Via ferratas – `via_ferratas.csv` (117)
**Source:** `sat_sentieri.kml.zip` (main), `osm_via_ferrata.json`. **Function:** `clean_via_ferratas`.

Team decision of 27/11: the SAT EEA segments are the main source (71 named via ferratas against 62 named in OSM, and SAT has altitude, mountain group and grade); the via ferratas that are only in OSM are added.

| Term | SAT rows (72) | OSM-only rows (45) |
|---|---|---|
| `pathId` (key) | `sat:<numero>` | `osm:<osmId>` |
| `osmId` | OSM via ferratas within 100 m (`;`-separated) | relation, otherwise the first way |
| `name` | `denominaz` | OSM `name` (11 unnamed) |
| `viaFerrataScale` | SAT grade F, PD, D or MD (`difficolta` without `EEA-`) | OSM `via_ferrata_scale` converted to the SAT grade, see below |
| `length` | `lun_planim` (m) | computed on the geometry (m) |
| `maxAltitude` | `quota_max` (m) | empty (not in OSM) |
| `isInMountainGroup` | `gr_mont` | empty (spatial join in Phase 4) |
| `startsAt`, `endsAt` | those of the same entity in `trails.csv` | the free ends of the OSM geometry, see below |
| `geometry` | track | ways |

`satCode` is used only to build `pathId`; `minAltitude`, `durationOutbound` and `source` are not in the teleology and are removed.

- **`startsAt` / `endsAt` of the OSM-only via ferratas** (`via_ferrata_ends`, rule of the dataset alignment: first and last point of the geometry; `endsAt` empty when unknown): the free ends of the OSM pieces, that is the ends not shared by two pieces. 39 via ferratas are one line and get both. 6 are in pieces with 4 or 8 free ends and get only `startsAt` (the first free end in the geometry). A free end within 5 m of a trail point is that trail point (2). Otherwise it is a new trail point (82), without name and elevation, because OSM gives neither. When it lies on a SAT track (10), that trail passes through it. **OSM gives no direction:** `startsAt` can be the top of the via ferrata. Only 7 of the 45 have a known elevation at both ends, so the direction cannot be checked; a terrain model would tell, but the team uses none. *Open point.*

- **Same entity as the EEA trails (decision of 02/12):** the 72 SAT rows are the 72 EEA trails of `trails.csv` (same track, length and name) and keep the same `pathId` (`sat:<numero>`): each is one entity that is both a Trail and a Via Ferrata, as the 6 summits that are both Landform and ScenicSpot. Trail and ViaFerrata are therefore no longer disjoint in the teleontology and the teleology (Route stays disjoint from both). No change to the data: the entity has the trail columns in `trails.csv` and the via ferrata columns in `via_ferratas.csv`.

- **OSM pieces:** a via ferrata is split into several OSM ways. The 11 relations keep their ways; the 129 ways outside a relation are grouped by name, or, when unnamed, by shared end points: 114 OSM via ferratas in all, every piece kept (team decision of 27/11).
- **Same via ferrata in both:** an OSM via ferrata with a vertex within 100 m of a SAT EEA track is the same via ferrata. 69 OSM via ferratas match one of 50 SAT segments: they are not added, and their ids go into `osmId` of the SAT row. 45 are only in OSM (34 named) and are added.
- **Grade of the OSM-only rows:** the OSM wiki (`Key:via_ferrata_scale`) gives the Italian grades 0 F, 1 PD, 2 PD, 3 D, 4 TD, 5 ED, 6 ED. SAT has F / PD / D / MD, so 0 → F, 1–2 → PD, 3 → D, 4–6 → MD (TD and ED are mapped to the top SAT grade; `+`/`-` are ignored). 30 of the 45 have a scale; 15 have no grade. The original OSM number is not kept.
- **Long SAT segments:** some EEA segments are long equipped alpine paths rather than classic via ferratas, for example O500 "Sentiero alpinistico attrezzato delle Cime" (50.9 km, 22 h 15 min) and O336 "Via ferrata alpinistica Claudio Costanzi" (18 km). The lengths are right (they match the tracks), but they matter for CQ10 ("longest via ferrata").
- The SAT EEA segments stay also in `trails.csv`, because they are trails of the SAT catalogue.

### Points of interest – one file per entity type
**Source:** `osm_restaurants_huts.json`, `osm_malghe_agriturismi.json`, `osm_peaks_passes.json`, `osm_lakes_viewpoints.json`, `osm_parking.json`, `pat_agritur_attivi.xls`. **Function:** `clean_pois`, `add_agriturismi`.

Terms of every file: `placeId` (`osm:<type>/<id>`, or `odt:<N_prog>` for the agriturismi of the official list; key), `osmId`, `name`, `latitude`, `longitude`, `elevation` (OSM `ele`, m; `ele=0`, 1 restaurant, → empty), `locatedIn` (see Spatial joins), plus `kind` except for parkings.

| File | Rows | `kind` (rows) | Rule |
|---|---|---|---|
| `food_places.csv` | 1611 | `malga` (182) | name starts with "Malga" and it is a restaurant, café, hut, bivouac or farm shop, or a malga in the official list of the agriturismi |
| | | `agriturismo` (193) | in the official list and serves meals to passers-by (164), see below; only in OSM (29): `guest_house=agritourism`, `agritourism`, or a restaurant with "Agritur" in its name |
| | | `restaurant` (1453) | `amenity=restaurant` |
| `shelters.csv` | 342 | `mountain hut` (185) | `tourism=alpine_hut` (also when it has `amenity=restaurant`) |
| | | `bivouac` (157) | `tourism=wilderness_hut` or `amenity=shelter` + `shelter_type=basic_hut` |
| `landforms.csv` | 2713 | `peak` (1981) | `natural=peak` |
| | | `mountain pass` (732) | `natural=saddle` or `mountain_pass=yes` |
| `scenic_spots.csv` | 1343 | `lake` (404) | `natural=water` + `water=lake` (254); `water=reservoir` (22), `water=pond` (12) or no `water=*` tag (116) with a lake name, see below |
| | | `viewpoint` (939) | `tourism=viewpoint` |
| `parkings.csv` | 10857 | – | `amenity=parking`, all (team decision of 27/11) |

- A food place can have several kinds, `;`-separated, as in the Purpose Formalization Sheet (177 of 1611, for example a malga that is also a restaurant: `malga;restaurant`); the rows in the table count every kind. Food places and shelters are exclusive: an element goes to one file only, in the order Malga, mountain hut, bivouac, agriturismo, restaurant. Peaks and viewpoints are not: 6 summits are tagged in OSM as both (for example Piz Galin, Cima Celva). They are in `landforms.csv` and in `scenic_spots.csv` with the same `placeId`, which is allowed, because the place entity types are not disjoint in the teleology. No element is both lake and viewpoint; such an element would get `kind` = `lake;viewpoint`.
- **Agriturismi:** the main source is the list "Agritur attivi" of Open Data Trentino (version of 26/03/2024), OSM is the fallback (Purpose Formalization Sheet). The list has 503 active farms; 205 serve meals to passers-by (`Servizio_Ristorante_per_passanti`) and are food places, because the term Agriturismo is a farm "that offers visitors meals". Only name, position and the malga flag are used. The personal data of the farmers (tax code, phone, e-mail) are not kept, and the altitude of the list neither: for some malghe it is the one of the farm in the valley (Malga Mondifrà 782 m against 1637 m in the SAT catalogue, Malga di Fondo 987 m against 1490 m).
  - **Same farm in OSM (119):** same municipality and same name, without accents and generic words (Agritur, Maso, Ristorante …); or one name contained in the other, when the OSM element is called Agritur or Malga, within 250 m if the list has the position. Three were matched by hand (Malga Mondifrà, Agritur Klopfhof, Agritur Tinglerhof). Name, position and `osmId` stay those of OSM, `placeId` becomes `odt:<N_prog>`. 8 of them are elements named "Malga" that OSM does not tag as a food place (for example Malga Monzoni). For 4 the two positions are 325 m to 3.4 km apart.
  - **Only in the list (45):** added with the position of the list, kept only if it falls in the municipality of the farm; `osmId` is empty.
  - **Left out (41):** not found in OSM, and without a valid position in the list (names in `cleaned/cleaning_report.txt`). *Open point.*
  - **Filtered out (20):** OSM agriturismi that, in the list, do not serve meals to passers-by (rooms only or tastings).
  - **Checks:** the file is read with a small `.xls` reader in the script (the standard library has none); its 516 rows are the same as in the macOS Quick Look preview of the file, which only shows the dates differently. The matches whose names differ were reviewed one by one.
- **Lakes:** every `water=lake` (254). A reservoir, a pond or a water body with no `water=*` tag is a lake when a part of its name starts with a word for lake: Lago, Laghetto, Laghetti, Laghi, Laghet, Trentino dialect Laghestel(lo), Ladin Lac, Lach, Lech, Lagusel, Lagostèl, Mocheno Sea ("Sea va Hardimbl - Lago di Erdemolo"). That gives 22 reservoirs (for example Lago di Stramentizzo, Lago di Fedaia), 12 ponds (Lago di Ledro, which OSM tags as a pond, Lago del Palù, Laghestello) and 116 water bodies without the tag (for example Lago del Careser, Laghetto dei Poiani). Left out: 72 with other names (Bacino …, Vasca …, Acquedotto …, Pozza …, Biotopo, Alveo del Lago Presena) and 1148 without a name, because a pond cannot be told from a tank. Some names belong to groups of lakes (Tre Laghi, Laghetti d'Albiolo), and each water body is kept. A lake mapped twice is merged in Phase 4, like the other places.
- **Parkings:** public, private (1927) and customer (1757) parkings stay together, without an `access` term (team decision of 28/11).
- **Filtered out:** 947 elements named "Malga" that are buildings (520), place names (253), tourism objects such as signposts (92), others (82); 45 farm shops not named "Malga". `opening_hours`, `capacity`, `fee` and `cuisine` are not in the teleology (no CQ uses them).

### Public transport – `public_transport_stops.csv` (4027), `public_transport_journeys.csv` (122)
**Source:** `gtfs_extraurbano.zip`, `gtfs_urbano.zip`, `osm_transport.json`. **Function:** `clean_transport`.

Terms: `placeId` (`gtfs:<feed>:<stop_id>` or `osm:<type>/<id>`, key), `osmId`, `name`, `latitude`, `longitude`, `elevation`, `kind` (bus stop / train station / cable car station), `locatedIn` (see Spatial joins). The operator, the GTFS lines and the opening period are not in the teleology and are removed.

- **Bus stops:** 2719 (extraurbano) + 1114 (urbano) GTFS stops served by at least one bus. The 38 stops served only by train or cable car are taken from OSM instead.
- **Filtered out:** 102 extraurbano stops outside the Provincia di Trento (for example Salorno and Egna in South Tyrol, Falcade and Primolano in Veneto), because all the other sources are limited to the province. The test is point-in-polygon on the 16 Comunità di Valle boundaries.
- **Train stations:** 69 OSM `railway=station`/`halt`. The 2 stations tagged `station=funicular` (Bastione and Riva del Garda) are not train stations: their `kind` is `cable car station`.
- **Cable car stations:** for each end of the 71 gondola and cable car lines, the nearest OSM `aerialway=station` within 50 m: 123 stations (13 ends have none). The other 459 aerialway stations serve ski lifts and are filtered out.
- **Public Transport Journeys, cable cars:** a ride from one station of a line to the other, in both directions, because a cable car carries people up and down. Terms: `from`, `to` (the `placeId` of the cable car stations at the two ends of the line), `travelTime` (OSM `aerialway:duration`, minutes: `7.5`, `6:10` = 6 min 10 s; 86 of the 122 rides) and `transfers` = 0 (one vehicle). 61 of the 71 lines have a station at both ends, which gives 122 rides; the other 10 lines have no `from` or `to` and are left out. No two lines join the same two stations, so `from` + `to` is a key, as the teleology wants. The bus and train journeys (GTFS) are not computed yet.

### Municipalities and valleys – `municipalities.csv` (166), `valleys.csv` (16)
**Source:** `osm_municipality_boundaries.json`, `osm_valley_boundaries.json`, `osm_places.json`. **Function:** `clean_areas`.

Terms: `name` (key, as in OSM), `osmId`, `latitude`/`longitude` of the centre (the `admin_centre` node for 165, the middle of the bounding box for 1). The ISTAT code (`ref:ISTAT`, in OSM for all 166) is not a term and is not kept. Valleys are the 16 Comunità di Valle (`name`, `osmId`). `isInValley` of each municipality: see Spatial joins.

### Weather – `weather_points.csv` (1051), `weather_observations_snow.csv` (6185)
**Source:** `weather_points.json`, `meteotrentino_snow_fields.xml`, `meteotrentino_snow_history.csv` (and `meteotrentino_stations.xml` for the UTM test). **Function:** `clean_snow`.

- **Weather points:** 996 model points (2.5 km grid inside the province, from `weather_points.json`, `kind` = "model point") and the 55 snow fields, with `pointId` (= `snowFieldCode`), `latitude`/`longitude` converted from UTM 32N (the labels `utmlat`/`utmlon` are swapped in the source), `elevation`, `kind` = "snow field", `snowFieldName`, `isInValley` (see Spatial joins). `snowFieldCode` and `snowFieldName` are empty for the model points.
- **Snow observations:** one row per field, day and variable, with the terms of the table: `observedAt` (the `pointId` of the snow field), `date` (xsd:dateTime, `2025-11-30T00:00:00`), `observationType`, `value`, `unit`, `source`. Two variables: `snow depth` (from `HSnum`, cm; 3594 rows) and `new snow` (from `HNnum`, cm; 2591 rows). When `HN` is `///` or empty (1003 field-days) fresh snow was not observed and there is no `new snow` row. Where `HN` is `999` (65 rows) Meteotrentino publishes `HNnum` = 1; the published `HNnum` is kept.
- **Filtered out:** 95 rows of field 10AG, which is not in the field list and has no coordinates. On 19 field-days with more than one observation the latest of the day is kept.
- Shape: one row per point, day and variable, as Weather Observation is defined in the terms table (`observationType`, `value`, `unit`; key = point + date + type, as in Identifying attributes). Team decision of 29/11, replacing the one-row-per-day shape of 27/11.

### Car journeys – `car_journeys.csv` (171478)
**Source:** `osrm_car_journeys.json` (OSRM demo server, OpenStreetMap roads). **Function:** `clean_car_journeys`.

- **What:** the journeys CQ9 needs ("which via ferratas can I reach in less than X minutes by car from municipality Y?"). They go from the centre of each of the 166 municipalities to each parking within 1 km of a via ferrata (1037 parkings). Phase 4 keeps the parkings near the start of a via ferrata (`isNear`).
- **Terms:** `from` (the municipality `name`), `to` (the parking `placeId`), `travelTime` (OSRM seconds → minutes, one decimal). The road distance is not a term and is not kept.
- **Filtered out:** 4 parkings farther than 500 m from a road open to cars. OSRM moves every point to the nearest road, so for them the driving time does not reach the parking. That leaves 166 × 1033 = 171,478 journeys.
- **Unit check:** road distance / driving time gives a median of 57 km/h on the journeys over 2 km, and no road is shorter than the straight line between its two points. The longest journey from Trento takes 181 min, to a parking in Ville d'Anaunia at the end of a forest road (55 km at 18 km/h). Trento → Canazei takes about 117 min for 116 km.
- **Checks:** a separate script recomputes `travelTime` from the raw file, and confirms that every parking within 1 km of a via ferrata (haversine) is in the file.

### Spatial joins – `locatedIn`, `isInValley`
**Source:** `osm_municipality_boundaries.json`, `osm_valley_boundaries.json`. **Function:** `spatial_joins`, the last step on the cleaned files. Its point in polygon, `area_index`, is also the province filter of the GTFS stops.

- **Point in polygon:** even-odd ray casting on all the member ways of a boundary relation, so the 3 inner rings of the municipalities are holes. A point outside every area but within 5 m of a boundary takes the nearest area. This is the same tolerance as for the trail points, and these points are passes and peaks on the province border. Farther than 5 m the cell is empty: the place is outside the Provincia di Trento, whose municipalities are not in the data.
- **`isInValley` of the municipalities:** the valley of a grid of points every 0.003° (about 300 m) inside each municipality, 80,391 points in all, at least 21 per municipality (Carzano). For all 166 municipalities 100% of the points are in the same valley, so each has exactly one valley, as the teleology requires; the script stops if a municipality has less than 99% of its points in one valley. Municipalities per valley: Giudicarie 25, Val di Non 23, Valsugana e Tesino 18, Vallagarina 17, Alta Valsugana e Bersntol 15, Valle di Sole 13, Val di Fiemme 9, Alto Garda e Ledro 7, Valle di Cembra 7, Rotaliana-Königsberg 6, Fascia 6, Primiero 5, Paganella 5, Territorio Val d'Adige 4, Altipiani Cimbri 3, Valle dei Laghi 3.
- **`isInValley` of the weather points:** all the 996 model points and 53 of the 55 snow fields are inside a valley. PAMPEAGO - MONSORNO (17 m) and PASSO VALLES (36 m) fall just outside the province boundary with their coordinates converted from UTM, and take the valley at that distance (Val di Fiemme and Primiero; the second nearest is 3.9 and 2.8 km away): for the snow fields the tolerance is 50 m.
- **`locatedIn`** (one municipality per place, as the teleology wants):

| File | Inside a municipality | On the province border (≤ 5 m) | Outside (empty) |
|---|---|---|---|
| `trail_points.csv` | 2364 | 14 | 50: SAT trails and via ferratas that leave the province, up to 2.2 km beyond the border |
| `landforms.csv` | 2708 | 5: Passo di Campogrosso, Monte Serauta, Sas Becè, Forcella a Vu, Passo di Ombrettola (0 m) | 0 |
| `scenic_spots.csv` | 1340 | 0 | 3: Lago di Garda, Lago d'Idro, Lago di Stramentizzo (the centre of the lake is outside the province) |
| `shelters.csv` | 340 | 1: Capanna Lagoscuro (4.9 m) | 1: Rifugio Flora Alpina (16 m) |
| `food_places.csv` | 1611 | 0 | 0 |
| `parkings.csv` | 10855 | 1 | 1 |
| `public_transport_stops.csv` | 4027 | 0 | 0 |

- **Points on the line between two municipalities:** a point exactly on the boundary between two municipalities belongs to both. These are often peaks and passes, because the boundary runs along the ridge. The ray casting gives one of the two. The check found 45 such points where another method picks the other municipality.
- **Checks:** a separate script rebuilds the closed rings from the OSM ways and runs the point in polygon with matplotlib. Every place inside one municipality gets the same municipality; for the points on a boundary line the written municipality touches the point; the 5 m rule is confirmed with haversine distances. 300 random points inside each municipality fall in its written valley (100%). 16 known municipalities, one per valley, have the right valley (for example Trento → Territorio Val d'Adige, Cles → Val di Non, Canazei → Comun General de Fascia). Known places are in their municipality: the train stations of Trento, Rovereto, Pergine Valsugana, Mezzocorona, Malé and Ala, and the lakes of Molveno, Levico, Tovel and Cei. The other columns of the files are unchanged, and a second run gives the same files.

### Open-Meteo – `weather_observations_*.csv` (2,383,506 rows in 7 files)
**Source:** `openmeteo_weather_points.json`, `openmeteo_weather_codes.json`. **Function:** `clean_openmeteo`.

One row per point, day and variable, as for the snow observations, from 1 Oct 2025 to 30 Sep 2026 (365 days, no missing value in the source). There is one file per variable, because together they pass the 100 MB that GitHub accepts for a file.

| File | `observationType` | `unit` | Points | Rows | Range | CQs |
|---|---|---|---|---|---|---|
| `weather_observations_precipitation.csv` | precipitation | mm | 1051 | 383,615 | 0–71.1 | rain + snow (as water), not needed by a CQ alone |
| `weather_observations_rain.csv` | rain | mm | 1051 | 383,615 | 0–71.1 | CQ5, CQ39 |
| `weather_observations_snowfall.csv` | snowfall | cm | 1051 | 383,615 | 0–25.55 | CQ16, CQ17 |
| `weather_observations_snow_depth.csv` | snow depth | cm (from m) | 1051 | 380,021 | 0–166 | CQ14, CQ15, CQ27, CQ28, CQ29 |
| `weather_observations_cloud_cover.csv` | cloud cover | % | 1051 | 383,615 | 0–100 | CQ6, CQ20 |
| `weather_observations_wind_gust.csv` | maximum wind gust | km/h | 1051 | 383,615 | 7.2–119.2 | CQ8 |
| `weather_observations_weather_code.csv` | weather code | WMO code | 234 (within 2 km of a via ferrata) | 85,410 | 0–99 | CQ8 (thunderstorm = 95, 96, 99) |

- **Filtered out:** temperature and mean wind speed (no CQ uses them).
- **Snow depth from two sources:** for a snow field, Meteotrentino and Open-Meteo give the snow depth of the same day: 3594 point-days. Point + date + type is the key of an observation, so only one value can stay: the measured one (Meteotrentino). The model value is left out. On these days the model differs from the measure by 10 cm (median), up to 2 m.
- **Resolution of the model:** the 1051 points fall in 98 cells of the weather model. Precipitation, cloud cover and wind gust are the same for all the points of a cell, and (except in one cell) the snow depth too, whatever the altitude of the point. Rain and snowfall also depend on the altitude (661 and 641 different series).
- **Checks:** a separate script (pandas) recomputes every value from the raw files: no difference, no missing point-day, no duplicated key among all the 2,389,691 observations. The valley of the 1051 points is confirmed with matplotlib. A second run, with Python 3.9, gives the same files.
