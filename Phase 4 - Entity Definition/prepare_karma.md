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
| `TrailPoint.csv`, `Landform.csv`, `ScenicSpot.csv`, `Shelter.csv`, `FoodPlace.csv` | 2029, 2711, 1339, 340, 1593 | `locatedIn` → Municipality, `weatherPoint` → WeatherPoint |
| `Parking.csv`, `PublicTransportStop.csv` | 10857, 4027 | `locatedIn` → Municipality |
| `Municipality.csv`, `WeatherPoint.csv` | 166, 1051 | `isInValley` → Valley |
| `Valley.csv`, `MountainGroup.csv` | 16, 66 | – |
| `CarJourney.csv` | 43326 | `from` → Municipality, `to` → Parking |
| `PublicTransportJourney.csv` | 34771 | `from`, `to` → PublicTransportStop |
| `WeatherObservation_sample.csv` | 700 | `observedAt` → WeatherPoint |

Tables with two columns:

| File | Rows | Content |
|---|---|---|
| `composedOf`, `passesThrough`, `crosses`, `connectsTo`, `accessedBy`, `isNear`, `passesNear`, `isInValley`, `isInMountainGroup_HikingPath`, `isInMountainGroup_Landform` | as in `bridge_tables.md` | a link: both columns are uris |
| `kind_Place`, `osmId_Place`, `osmId_HikingPath` | as in `bridge_tables.md` | `uri` and a value: an entity can have more than one |
| `HikingPath_geometry` | 1271 | `uri` and `geometry` (WKT), apart because a cell can have 780,000 characters |

- **Entities in two files:** 72 via ferratas are also trails, 10 huts are also food places, 6 summits are also viewpoints. They have the same `uri` and the same values in both files, so they become one node with two classes.
- **Weather observations:** 1,596,911 of the 2,389,691 rows of Phase 2 are in `karma/csv/weather/`, one file per variable (up to 71 MB each, 290 MB in all): the ones the CQs use (team decision of 16/12). `precipitation` is left out, because no CQ uses it (rain and snowfall are there), and the wind gusts and the weather code are only at the 82 weather points of the via ferratas (CQ8). A file `WeatherObservation_precipitation.csv` from an earlier run is not used any more: delete it. They are too big for the repository: run the script to have them. All of them have the columns of `WeatherObservation_sample.csv`, so the model can be made on the sample and applied to the others.
- **Car journeys:** only the ones CQ9 needs, to the 261 parkings that are near the start of a via ferrata or are the start (43,326 of 171,478).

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

The numbers of 1 and 2 are those of 15/12, before the decisions of 16/12 (one more place, fewer observations, more values in `Route.csv`).

1. The files read as Karma will (column → property, file → class) against every axiom of `hmkg.owx`: domain, range and datatype, allowed values, functional and irreflexive properties, exactly one valley, keys, disjoint classes. No error in 104,346 entities and 567,759 triples; all the 47 properties are used. The same check finds all the errors put on purpose in a copy of the files.
2. Every value traced back to Phase 2 with pandas, without the functions of the project: no difference, also in the 2,389,691 observations, apart from the ones listed above (16 names of trails, elevations) and one name and four elevations taken from the replaced place.
3. CQ9, CQ22, CQ35 and CQ37 answered from these files only: the same results as on the data of the steps before.

**Not tested:** the import in Karma. On the first file check that an empty cell gives no triple, and set the literal types (`xsd:integer`, `xsd:decimal`, `xsd:dateTime`, `xsd:boolean`) as in the ontology.
