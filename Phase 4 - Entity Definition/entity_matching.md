# Entity matching (points 5–7 of the Phase 4 plan)

Which records of different sources are the same entity, which field of each source gives which property, and which value stays when two sources disagree (L21, Entity Matching: schema level and data level). The numbers come from `Phase 2 - Language Definition/data_layer/cleaned/cleaning_report.txt` and from `entity_matching.py`.

## 5. Entities with more than one source

| Entity type | Sources | Link key | Coverage | Where |
|---|---|---|---|---|
| Trail | SAT catalogue, OSM hiking relations | OSM `reg_ref` = SAT `numero` | 1078 of the 1080 SAT trails have an OSM relation | Phase 2, `clean_trails` |
| Via Ferrata | SAT catalogue (EEA trails), OSM via ferratas | geometry: an OSM vertex within 100 m of the SAT track | 72 SAT; 69 of the 114 OSM via ferratas match one of 50 SAT ones; 45 only in OSM | Phase 2, `clean_via_ferratas` |
| Via Ferrata = Trail | SAT catalogue | same SAT number | the 72 SAT via ferratas are the 72 EEA trails: one entity, two types, same `pathId` | Phase 2 |
| Municipality | SAT names, OSM boundaries | name without accents and case; FAEDO → San Michele all'Adige (merged in 2020) | all the SAT names found | Phase 2, `clean_areas` |
| FoodPlace | official list of the agriturismi, OSM | same municipality and same name | 205 farms: 119 also in OSM, 45 only in the list, 41 without a position (left out) | Phase 2, `add_agriturismi` |
| Public Transport Stop | GTFS, OSM | type of stop: buses from GTFS, trains and cable cars from OSM | 38 GTFS stops of trains and cable cars left out, they are the OSM stations | Phase 2, `clean_transport` |
| Weather Point | our grid, Meteotrentino snow fields | snow field code | 55 snow fields in both, 996 grid points | Phase 2, `clean_snow` |
| Weather Observation | Meteotrentino, Open-Meteo | point + date + type | 3594 snow depths in both | Phase 2, `clean_openmeteo` |
| **Trail points = places** | SAT start / end points and junctions, OSM places, list of the agriturismi | type of place + name + distance, or position (see below) | 400 of the 2428 trail points are one of 365 places | **`entity_matching.py`** |
| **Places twice in OSM** | OSM | same name, within 50 m (23), or two names of the same place, checked by hand, within 26 m (13, for example Lago d'oro = Ristorante Lago d'oro) | 36, of which 10 huts that are also mapped as a restaurant | **`entity_matching.py`** |
| **Trail points twice in SAT** | SAT | same name and same elevation, within 60 m | 27 replaced: 26 by another trail point, 1 by the lake that the other point already is | **`entity_matching.py`** |

One source only, no matching: Route, Landform, ScenicSpot, Shelter, Parking, Valley (OSM), Mountain Group (SAT), Car Journey (OSRM), cable car journeys (OSM).

### Trail points = places

`matching/place_matches.csv` says, for each trail point that is a place we already have, which place stays (`placeId` → `samePlaceAs`). The specific place stays and the trail point goes, as in the Purpose Formalization Sheet (`startsAt`: "the specific POI when the endpoint is one, otherwise a TrailPoint").

| Rule | Condition | Trail points |
|---|---|---|
| name | same type of place (first word of the SAT name: Rifugio, Malga, Passo, Cima, Lago …) within 100 m and a word of the name in common; passes and lakes, which are wide, up to 250 m when the whole name is the same. A name without a type ("I Crozzetti") must be the whole name of a natural place within 100 m | 330 |
| position | hut, pass or peak within 15 m, when the trail point has no name (43), or a name of the same type of place or with a word in common (17) | 60 |
| by hand | same place written in another way or language, for example Passo Carezza = Passo di Costalunga (list in the script) | 9 |
| twice in SAT | the same whole name and the same elevation (5 m) as another trail point within 60 m: SAT gives one name to the ends of tracks that do not touch, for example "Serrada" on the two sides of a road. One of the two stays, with the `kind` values of both | 27 |

- **Not matched on purpose:** names that say where the point is and not what it is ("pr. Malga …", "Versante …", "Bivio …"), unless the point is within 15 m of the place ("pr. Bocca de Savàl" is 0 m from Bocca Saval). `passesNear` (200 m) covers the others.
- **Kept as two places:** Baite Lanzòla and Bivacco Aldo e Mario (9 m, both bivouacs of the municipality of Borgo Valsugana). No source gives the two names together, and a wrong match would lose one of them (team decision of 16/12, `NOT_SAME` in the script).
- **Why 60 m for the points twice in SAT:** the 28 pairs with the same name and elevation are at most 58 m apart, the next one is at 119 m.
- **Why 15 m for the position only:** on the trail points with a name, the nearest hut, pass or peak within 15 m has a word of the name in common in 155 cases of 165.
- **Types of the 365 places:** mostly mountain passes (210 trail points), mountain huts (78), peaks (32), bivouacs (17), food places (39), lakes (16).
- **Effect on the network:** 625 trails, routes and via ferratas change `startsAt`, `endsAt` or `passesThrough`. No link between two paths is lost, and 48 more pairs of paths now meet at the same place: 32 because the SAT tracks reach the same hut or pass from different sides without touching, 16 because of the points twice in SAT.

**Checks**
1. Distances recomputed from the raw OSM coordinates (462 of 462 equal); every path keeps all its places; no start or end repeated in `passesThrough`; every place is within 205 m of the track (over 100 m only passes and lakes), and the centre of Lago Santo is 263 m from E414.
2. A second script with another method (string similarity) finds 246 matches: 244 are the same, the other 2 are points with two names ("Forcella Grande - Bivacco Mario Rigatti").
3. Elevation, not used by the rules: where both SAT and OSM give it (312 trail points) the median difference is 3 m, and 289 are within 20 m. Of the 23 above 20 m, all at most 47 m from the place, the terrain model of Open-Meteo (90 m) is closer to SAT in 20: the elevation in OSM is wrong, not the match (Rifugio Val di Fumo: SAT 1911 m, OSM 1997 m, model 1895 m).
4. Dry run of the whole graph with the rules below: no functional property with two values, no `isNear` from a place to itself, no class without its `kind`, no unknown id.
5. The points twice in SAT found again with another script: the same pairs, all in the same place; no link between two trails lost, no trail that now starts and ends at the same point because of them.

**How to use it.** The cleaned datasets of Phase 2 and the files in `karma_input/` still have the old ids. They are replaced in the bridge tables (4, `bridge_tables.py`) and, for the columns with one value, in the files for Karma (2), with these rules: a plain replacement of the ids would make the ontology inconsistent.

| Data | Rule | Without it |
|---|---|---|
| `startsAt`, `endsAt`, `passesThrough` | `replace()` in `entity_matching.py` | the path is not linked to the hut or the pass |
| `isNear.csv`, `passesNear.csv` | `replace_links()`: 165 and 41 rows less | 6 parkings near themselves (`isNear` is irreflexive) |
| `hasWeatherPoint_Place.csv` | the rows of the replaced ids are left out | 3 places with two Weather Points (the property is functional) |
| `connectsTo.csv` | computed again on the trails after `replace()`: 1647 pairs, the 1607 of now and 40 more | 40 pairs of trails that meet at the same place are not connected |
| `accessedBy.csv` | computed again in the same way: 78 pairs, the 77 of now and one more | the trail O305B, which ends where the via ferrata O315 starts (Vallone del Tuckett), is not linked to it |
| the other files in `karma_input/` | nothing to do, the rows do not change | – |
| place that stays | its own `placeId`, position and `locatedIn`; `elevation` as in section 7 | two values for functional properties (275 elevations, 18 municipalities) |
| place twice in OSM | the types and the `kind` values of both: the 10 huts that are also a restaurant are Shelter and FoodPlace | the restaurant is lost |

For the queries:
- A trail that connects to other trails (CQ35) is found with `connectsTo` (two trails share a Place) and not with `kind` junction: 299 of the junctions are now huts, passes or other places. With the junctions only, 995 trails instead of 1053.
- A trail can now start at the parking itself, so the parking near the start (CQ9, CQ22) is `isNear` or the start.

## 6. Schema level: which field gives which property

**Trail**

| Property | SAT | OSM |
|---|---|---|
| `pathId`, `satCode` | `numero` | – |
| `osmId` | – | relation id |
| `name` | `denominaz` | `name` |
| `difficulty` | `difficolta` | `cai_scale` |
| `length` | `lun_planim` | `distance` |
| `durationOutbound`, `durationReturn` | `t_andata`, `t_ritorno` | – |
| `minAltitude`, `maxAltitude` | `quota_min`, `quota_max` | – |
| `osmAscent` | – | `ascent` |
| `isInMountainGroup` | `gr_mont` | – |
| `crosses` | `comuni_toc` | – |
| `startsAt`, `endsAt` | track, `loc_inizio`, `loc_fine` | – |
| `geometry` | track | – |

**Via Ferrata**

| Property | SAT | OSM |
|---|---|---|
| `pathId` | `numero` | first way or relation (only when not in SAT) |
| `osmId` | – | way and relation ids |
| `name` | `denominaz` | `name` |
| `viaFerrataScale` | `difficolta` (EEA-F, PD, D, MD) | `via_ferrata_scale` (0–6, converted) |
| `length` | `lun_planim` | from the geometry |
| `maxAltitude` | `quota_max` | – |
| `geometry` | track | ways |

**Places**

| Property | SAT trail point | OSM | List of the agriturismi |
|---|---|---|---|
| `placeId` | `tp:` + position | `osm:` + type and id | `odt:` + `N_prog` |
| `name` | `loc_inizio`, `loc_fine` | `name` | `Denominazione_Agriturismo` |
| `latitude`, `longitude` | end of the track | node or centre | `Latitudine`, `Longitudine` |
| `elevation` | `quota_iniz`, `quota_fine` | `ele` | – (not reliable) |
| `kind` | named point, junction | from the tags | `malga`, `Servizio_Ristorante_per_passanti` |

**Weather Observation**

| Property | Meteotrentino | Open-Meteo |
|---|---|---|
| `value` of type snow depth | `HSnum` (cm) | `snow_depth_max` (m → cm) |
| `value` of type new snow / snowfall | `HNnum` (cm) | `snowfall_sum` (cm) |

## 7. Data level: which value stays

| Property | Value that stays | Why | Status |
|---|---|---|---|
| Trail: `difficulty` | SAT | official catalogue of the body that manages the trails; OSM `cai_scale` agrees on 1050 of 1067 trails | applied |
| Trail: `length` | SAT | official; OSM is 3% longer (median) | applied |
| Trail: `name` | SAT | official, but only 391 of 1080 trails have one; OSM has the name of 16 of the other 689 | applied; the 16 names of OSM are taken in the files for Karma (`prepare_karma.py`) |
| Trail: `osmAscent` | OSM, empty when it is impossible | only OSM has it; on 19 trails it is lower than the climb from the start to the end in SAT (E516: 2 m for a climb of 992 m) | applied in Phase 2 |
| Via Ferrata: all | SAT, OSM only for the 45 that SAT does not have | official grade, length and altitude | applied |
| Place: `latitude`, `longitude` | OSM | the SAT point is the end of the track, not the building or the pass (14 m away, median) | applied in `place_matches.csv` |
| Place: `name` | OSM, SAT if OSM has none (1 pass) | mixed case and both languages | applied in the files for Karma |
| Place: `elevation` | SAT (nearest trail point) for the 336 matched places that have it, OSM for the others | where they differ by more than 20 m, SAT is closer to the terrain model in 20 cases of 23; 45 places have no elevation in OSM | applied in the files for Karma |
| Agriturismo: `placeId` and being a food place | official list | register of the Province | applied |
| Agriturismo: name and position | OSM, the list if not in OSM | the list has a position for half of the farms, sometimes wrong by some km | applied |
| Municipality: `name` | current name, as in OSM | after the mergers | applied |
| Weather Observation: snow depth of a snow field | Meteotrentino | measured, Open-Meteo is a model | applied |

The value of the other source is not lost: `osmId` keeps the link to OSM next to the SAT or list id, and `place_matches.csv` keeps both names and both elevations.
