# CSV files for Karma (point 2 of the Phase 4 plan)

`prepare_karma.py` writes in `karma/csv/` everything that has to be mapped in Karma, and only that: **in Karma use the files of `karma/csv/`**, not the ones of `karma_input/` and `bridge_tables/`, which are the steps before.

```bash
python3 entity_matching.py    # matching/place_matches.csv
python3 bridge_tables.py      # bridge_tables/
python3 prepare_karma.py      # karma/csv/
```

If a file of Phase 2 or of `karma_input/` changes, run the three again (about one minute, standard library only).

## Files

The name of the file is the class, the names of the columns are the properties (`name` → `has_name`). `uri` is always the first column and the key of the row. An arrow means that the column holds the uri of another entity.

| File | Rows | Columns that are links |
|---|---|---|
| `Trail.csv` | 1080 | `weatherPoint` → WeatherPoint, `startsAt`, `endsAt` → Place |
| `ViaFerrata.csv` | 117 | `weatherPoint` → WeatherPoint, `startsAt`, `endsAt` → Place |
| `Route.csv` | 146 | `startsAt`, `endsAt` → Place |
| `TrailPoint.csv`, `Landform.csv`, `ScenicSpot.csv`, `Shelter.csv`, `FoodPlace.csv` | 2002, 2711, 1339, 340, 1593 | `locatedIn` → Municipality, `weatherPoint` → WeatherPoint |
| `Parking.csv`, `PublicTransportStop.csv` | 10857, 4027 | `locatedIn` → Municipality |
| `Municipality.csv`, `WeatherPoint.csv` | 166, 1051 | `isInValley` → Valley |
| `Valley.csv`, `MountainGroup.csv` | 16, 66 | – |
| `CarJourney.csv` | 43326 | `from` → Municipality, `to` → Parking |
| `PublicTransportJourney.csv` | 34771 | `from`, `to` → PublicTransportStop |
| `WeatherObservation_sample.csv` | 700 | `observedAt` → WeatherPoint |

Tables with two columns:

| File | Rows | Class of the first column | Property | Class of the second column |
|---|---|---|---|---|
| `composedOf` | 224 | Route | `composedOf` | Trail |
| `accessedBy` | 78 | ViaFerrata | `accessedBy` | Trail |
| `connectsTo` | 1647 | Trail | `connectsTo` | Trail |
| `passesThrough` | 1922 | Trail | `passesThrough` | Place |
| `passesNear` | 3501 | Trail | `passesNear` | Place |
| `crosses` | 1739 | Trail | `crosses` | Municipality |
| `isNear` | 5474 | Place | `isNear` | Place |
| `isInValley` | 1533 | HikingPath | `isInValley` | Valley |
| `isInMountainGroup_HikingPath` | 1369 | HikingPath | `isInMountainGroup` | MountainGroup |
| `isInMountainGroup_Landform` | 2409 | Landform | `isInMountainGroup` | MountainGroup |
| `osmId_HikingPath` | 1368 | HikingPath | `osmId` | (value) |
| `osmId_Place` | 17009 | Place | `osmId` | (value) |
| `kind_Place` | 13274 | Place | `kind` | (value) |
| `HikingPath_geometry` | 1271 | HikingPath | `geometry` | (value, WKT) |

The classes are the domain and the range of the property in the ontology (only `kind` is different, see *In Karma*), and every entity of the column is in that class. HikingPath and Place are there only where the column has entities of more than one subclass: the precise class comes from the file of the entity. `osmId` and `kind` are apart because an entity can have more than one, `geometry` because a cell can have 780,000 characters.

- **Entities in two files:** 72 via ferratas are also trails, 10 huts are also food places, 6 summits are also viewpoints. They have the same `uri` and the same values in both files, so they become one node with two classes.
- **Weather observations:** 1,596,911 of the 2,389,691 rows of Phase 2 are in `karma/csv/weather/`, 19 files with the name of the variable and at most 100,000 rows each (up to 18 MB, 290 MB in all): the ones the CQs use (team decision of 16/12). `precipitation` is left out, because no CQ uses it (rain and snowfall are there), and the wind gusts and the weather code are only at the 82 weather points of the via ferratas (CQ8). The script deletes the weather files of an earlier run. They are too big for the repository: run the script to have them. All of them have the columns of `WeatherObservation_sample.csv`, so the model can be made on the sample and applied to the others.
- **Car journeys:** only the ones CQ9 needs, to the 261 parkings that are near the start of a via ferrata or are the start (43,326 of 171,478).

## In Karma

Done in December with Karma: the 21 files of trails, places and links (Thomas), the other 9 files and the weather observations (Matteo). The RDF is in `karma/rdf/<file>.ttl`, the model in `karma/r2rml/<file>-model.ttl`. The last 7 files and the weather were done by applying in Karma (*Apply R2RML Model*) a model written from the columns of the CSV in the format of the models before, and publishing RDF and model from Karma.

- **Base URI:** `http://knowdive.disi.unitn.it/hmkg/`, to set for every file (Karma proposes a localhost one).
- **Two columns with the same class** (`connectsTo`, `isNear`, `startsAt` and `endsAt`): two nodes, for example `Place1` and `Place2`.

- **Rows to import: write 0** (all the rows). Karma proposes 10,000, and `CarJourney`, `PublicTransportJourney`, `osmId_Place`, `kind_Place`, `Parking` and the weather files have more: the rest would be left out.
- **More than 100,000 rows:** Karma loads the whole file in memory and can run out of it, so the weather files are in parts: with 100,000 rows it works.
- **`kind_Place`:** the domain of `kind` is the concrete classes, not Place: if Karma does not propose it, take it from the list of all the properties.
- **Empty cells:** Karma skips them, no empty value in the RDF.
- **Backslash:** Karma removes it when it reads the CSV. It changes one value: the food place `osm_node_6856716373` is `La Scala Bistrò /=\` in the CSV and `La Scala Bistrò /=` in the RDF. Left as it is.
- **Literal types**, as in the ontology:

| Literal type | Columns |
|---|---|
| `xsd:integer` | `length`, `elevation`, `elevationGain`, `osmAscent`, `minAltitude`, `maxAltitude`, `totalDuration`, `durationOutbound`, `durationReturn` |
| `xsd:nonNegativeInteger` | `transfers` |
| `xsd:decimal` | `latitude`, `longitude`, `travelTime`, `value` |
| `xsd:dateTime` | `date` |
| `xsd:boolean` | `isMultiDay` |
| (empty) | all the others that are not links: a literal without type is a `xsd:string` |

## Values decided here

- **Elevation of a place:** SAT when the place is also a trail point with an elevation, otherwise OSM (see `entity_matching.md`, section 7).
- **Name of a trail:** SAT, and OSM for the 16 trails that have a name only there.
- **Mountain groups:** the 66 groups, not the 95 strings of the SAT catalogue. A landform whose nearest trail is in two groups is in both (confirmed on 16/12).
- **Duration and elevation gain of a route:** OSM has them for 1 and 14 routes of 146. `derived_properties.py` adds 9 durations and 2 elevation gains, only for routes made of whole SAT trails (at least 95% of both tracks), with the duration of the direction in which each trail is walked. The other 136 durations and 130 gains stay empty (team decision of 16/12): the trails cover about half of a typical route, so their sum would be wrong (Sentiero Orizzonti Liberi: 80 minutes instead of 360). CQ18 and CQ19 answer only for the routes that have the value.

## URI scheme

Confirmed by the team on 16/12: `http://knowdive.disi.unitn.it/hmkg/<etype>/<id>`.

| Entities | `<etype>` | `<id>` | Example |
|---|---|---|---|
| Trail, Route, Via Ferrata | `hikingpath` | `pathId` | `hikingpath/sat_E101` |
| all the places | `place` | `placeId` | `place/osm_way_36743997` |
| Municipality, Valley, Mountain Group | `municipality`, `valley`, `mountaingroup` | `name` | `municipality/Trambileno` |
| Weather Point | `weatherpoint` | `pointId` | `weatherpoint/G007-020` |
| Weather Observation | `observation` | point, date, type | `observation/G007-020_2025-10-01_rain` |
| Car Journey, Public Transport Journey | `carjourney`, `publictransportjourney` | from, to | `carjourney/Ala_osm_way_…` |

- The subclasses have the `<etype>` of the superclass, because an entity can be in two of them.
- In `<id>` the accents are removed, and every other character that is not a letter, a digit, `.` or `-` becomes `_`. The script stops if two entities get the same uri.
- To change the scheme: `BASE` and `uri()` in `prepare_karma.py`, then run the script again.

## Checks

Done again on 16/12, after the decisions of the team.

1. The files read as Karma will (column → property, file → class) against every axiom of `hmkg.owx`: domain, range and datatype, allowed values, functional and irreflexive properties, exactly one valley, keys, disjoint classes. No error in 104,220 entities and 566,671 triples (of the observations only the sample); all the 47 properties are used. The same check finds all the errors put on purpose in a copy of the files.
2. Every value traced back to Phase 2 with pandas, without the functions of the project: no difference, also in the 1,596,911 observations, apart from the ones listed above (16 names of trails, elevations, duration and elevation gain of the routes) and one name and four elevations taken from the replaced place.
3. CQ9, CQ22, CQ35 and CQ37 answered from these files only: the same results as on the data of the steps before.
4. The 9 durations and 2 elevation gains computed for the routes, done again without the functions of the project: the same values.
5. `hmkg.owl` against `hmkg.owx`: the same classes, properties, domains, ranges, keys and disjoint classes.
6. On 26/12, the RDF of the 21 files mapped by Thomas compared with the CSVs in two ways (every triple, and column by column with pandas): 182,285 triples counted file by file, 151,655 different ones, the same as the CSVs except for the name with the backslash.
7. On 28/12, `check_karma.py`, which takes the classes and the datatypes from `hmkg.owl`, on all the 30 files without the weather: 585,895 different triples, the same as the CSVs except for the name with the backslash. No place has only the class Place, no path only HikingPath, and every entity that is linked has a class. The same script with `--weather` checks the weather files: the 1,596,911 observations are the same as in the CSVs, 11,178,377 triples. With the other files the entity graph has 11,764,272 different triples.

```bash
python3 check_karma.py             # the 30 files
python3 check_karma.py --weather   # the 19 weather files
python3 add_prefixes.py            # entity_graph/
```

## Files with the prefixes

Karma writes one triple for each line, with the whole uris. `add_prefixes.py` writes the 30 files again in `entity_graph/` with the namespace prefixes, as in slides 73-75 of lecture 21 (there with Protégé): 47 MB instead of 282. Read again with rdflib, they have the same triples as the files of `karma/rdf/`. These are the files to load in GraphDB, with `hmkg.owl`.

The RDF of the weather is about 130 MB for each file (2.1 GB in all), so it stays out of the repository.

## Problems met in Karma

| Problem | Cause | Solution |
|---|---|---|
| Base URI `http://localhost:8080/source/` in the first model of the weather | Karma proposes it and it had not been changed | Set to `http://knowdive.disi.unitn.it/hmkg/` in the model, published again. The RDF did not change, because all the uris are already whole in the CSVs |
| Rows after the first 10,000 would be left out | Default of *Rows to import* | 0 for every file; the check compares all the rows |
| Weather too big for one file | Karma keeps the whole file in memory | 19 files with at most 100,000 rows, each worksheet deleted after publishing |
| Last character of `La Scala Bistrò /=\` lost | Karma reads the backslash as an escape | Left as it is, one value of 585,895 triples |
| 182,285 triples in the first check, 151,655 really different | The same triple (often the class of a linked entity) is in more than one file | The check counts the different triples; GraphDB does the same |

Screenshots of the models in Karma: `karma/screenshots/`. Queries for GraphDB, with the expected results: `graphdb_checks.md`.
