# Bridge tables (point 4 of the Phase 4 plan)

A relation with more than one value does not fit in a CSV with one row per entity. `bridge_tables.py` writes one table per relation in `bridge_tables/`: two columns, one row per link, no empty cells, no link twice.

These tables have the ids of Phase 2. The files to map in Karma, with the uris, are the ones with the same name in `karma/csv/` (`prepare_karma.md`). The files with the same name in `karma_input/` are the input of the script: they still have the ids of the trail points that are now huts, passes or other places (see `entity_matching.md`).

| File | Link | Rows | From |
|---|---|---|---|
| `composedOf.csv` | Route → Trail | 224 | Phase 2, `routes.csv` |
| `passesThrough.csv` | Trail → Place (intermediate points only) | 1922 | Phase 2, `trails.csv`, with the places of the entity matching |
| `crosses.csv` | Trail → Municipality | 1739 | Phase 2, `trails.csv` |
| `connectsTo.csv` | Trail → Trail (each pair once) | 1647 | computed here: two trails that share a Place (start, end or intermediate point) |
| `accessedBy.csv` | Via Ferrata → Trail | 78 | computed here with the rule of `derived_properties.py`, on the places of the entity matching: the 77 of `karma_input/` and one more |
| `isNear.csv` | Place → Place (each pair once) | 5474 | `karma_input/`, with the places of the entity matching |
| `passesNear.csv` | Trail → Place | 3501 | `karma_input/`, with the places of the entity matching |
| `isInValley.csv` | HikingPath → Valley | 1533 | `karma_input/`, the same |
| `isInMountainGroup_HikingPath.csv` | HikingPath → Mountain Group | 1369 | Phase 2 (trails, SAT via ferratas) + `karma_input/` (routes, OSM via ferratas) |
| `isInMountainGroup_Landform.csv` | Landform → Mountain Group | 2409 | `karma_input/`, with the places of the entity matching, one group per row |
| `kind_Place.csv` | Place, `kind` | 13274 | Phase 2; a cell such as "junction;named point" is not a value of the ontology |
| `osmId_Place.csv` | Place, `osmId` | 17009 | Phase 2; a place that was twice in OSM keeps both ids |
| `osmId_HikingPath.csv` | HikingPath, `osmId` | 1368 | Phase 2 |

- The relations with one value at most (`startsAt`, `endsAt`, `locatedIn`, `weatherPoint`, `observedAt`, `from`, `to`, and `isInValley` of municipalities and weather points) have no bridge table: they are a column of the file of the entity (point 2).
- `connectsTo` and `isNear` are symmetric in the ontology: each pair is written once, and the reasoner (or `hmkg:has_connectsTo|^hmkg:has_connectsTo` in SPARQL) gives the other direction.

## Mountain groups

29 of the 95 names in `mountain_groups.csv` (Phase 2) are not a mountain group, but two or three groups in one string, because the field `gr_mont` of the SAT catalogue lists them with a comma ("MARZÒLA, VIGOLANA"). The real groups are 66, and each of them is also there on its own.

- **In the bridge tables it is solved:** one row per group. It concerns 33 trails (2 of them via ferratas), and in the files of `karma_input/` 29 rows of routes and OSM via ferratas and 132 landforms.
- **Also in the file of the entities:** `karma/csv/MountainGroup.csv` (point 2) has the 66 groups.
- **Landforms:** a landform whose nearest trail is in two groups is in both (confirmed on 16/12).
- The names in Phase 2 are not changed: `derived_properties.py` reads them, and its last check would stop.

## Checks

1. Every table rebuilt with pandas from the CSVs, without the functions of the project: 13 of 13 the same.
2. Every table against `hmkg.owx`: domain, range and values of `kind` right for every row, no link from an entity to itself, every place has a `kind` of its class.
3. Geometry: the places of `passesThrough` are at most 159 m from the track (over 100 m only 6 links to passes and lakes), the ones of `passesNear` at most 200 m. Four pairs of `isNear` are a little over 500 m (540 m at most), because the start of the trail is now the place and not the end of the track.
