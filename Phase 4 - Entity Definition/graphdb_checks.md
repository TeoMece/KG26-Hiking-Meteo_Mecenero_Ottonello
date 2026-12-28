# Checks to do in GraphDB

Queries to see that the data are all there and linked, after the import of `hmkg.owl` and of the 30 files of `entity_graph/` (and of the 19 weather files for the last one). The results written here were obtained on the same files with another SPARQL engine (pyoxigraph), without inference. The complete queries of the CQs are part of lecture 23.

All of them begin with:

```sparql
PREFIX etype: <http://knowdive.disi.unitn.it/etype#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
```

## 1. Entities for each class

```sparql
SELECT ?class (COUNT(DISTINCT ?entity) AS ?n)
WHERE { ?entity a ?class . FILTER(STRSTARTS(STR(?class), STR(etype:))) }
GROUP BY ?class ORDER BY DESC(?n)
```

| Class | Entities | Class | Entities |
|---|---|---|---|
| WeatherObservation | 1,596,911 | HikingPath | 1,271 |
| CarJourney | 43,326 | Trail | 1,080 |
| PublicTransportJourney | 34,771 | WeatherPoint | 1,051 |
| Place | 22,853 | Shelter | 340 |
| Parking | 10,857 | Municipality | 166 |
| PublicTransportStop | 4,027 | Route | 146 |
| Landform | 2,711 | ViaFerrata | 117 |
| TrailPoint | 2,002 | MountainGroup | 66 |
| FoodPlace | 1,593 | Valley | 16 |
| ScenicSpot | 1,339 | | |

With the inference of GraphDB `HikingPath`, `Place` and `Journey` have all the entities of their subclasses: 1,271 paths and 22,853 places (the same numbers, because all of them already have that class in some file) and 78,097 journeys, a class that is not in the files.

## 2. Entities that are linked but have no class

```sparql
SELECT DISTINCT ?o
WHERE { ?s ?p ?o . FILTER(isIRI(?o) && STRSTARTS(STR(?o), "http://knowdive.disi.unitn.it/hmkg/"))
        FILTER NOT EXISTS { ?o a ?class } }
```

No result.

## 3. CQ7: the via ferratas in a mountain group

```sparql
SELECT ?name ?maxAltitude
WHERE { ?ferrata a etype:ViaFerrata ; etype:has_name ?name ; etype:has_isInMountainGroup ?group .
        ?group etype:has_name "DOLOMITI DI BRENTA centrale" .
        OPTIONAL { ?ferrata etype:has_maxAltitude ?maxAltitude } }
ORDER BY ?name
```

11 via ferratas, from `Ferrata di Preore "Sentiero Artpinistico"` (without an altitude) to `VIA FERRATA SOSAT` (2485 m).

## 4. CQ9: the via ferratas that can be reached by car from Trento in less than 45 minutes

```sparql
SELECT ?name (MIN(?time) AS ?minutes)
WHERE { ?journey a etype:CarJourney ; etype:has_from ?town ; etype:has_to ?parking ; etype:has_travelTime ?time .
        ?town etype:has_name "Trento" .
        ?ferrata a etype:ViaFerrata ; etype:has_name ?name ; etype:has_startsAt ?start .
        { ?start etype:has_isNear|^etype:has_isNear ?parking } UNION { FILTER(?start = ?parking) }
        FILTER(?time < 45) }
GROUP BY ?ferrata ?name ORDER BY ?minutes
```

20 via ferratas; the first ones are `VIA FERRATA SPARAVEI` (15.3 minutes) and `VIA FERRATA "GIORDANO BERTOTTI"` (15.5).

## 5. CQ37: the trails in a valley that pass by a malga

```sparql
SELECT DISTINCT ?code ?trailName ?malgaName
WHERE { ?trail a etype:Trail ; etype:has_satCode ?code ; etype:has_isInValley ?valley ;
               etype:has_passesThrough|etype:has_passesNear|etype:has_startsAt|etype:has_endsAt ?malga .
        ?valley etype:has_name "Comunità di Primiero" .
        ?malga etype:has_kind "malga" ; etype:has_name ?malgaName .
        OPTIONAL { ?trail etype:has_name ?trailName } }
ORDER BY ?code
```

22 pairs of trail and malga, from E335B (Malga Fossernica di dentro) to E723 (Malga Fossetta).

## 6. CQ5: the trails in a valley without rain in the last 3 days (needs the weather)

```sparql
SELECT ?code (SUM(?mm) AS ?rain)
WHERE { ?trail a etype:Trail ; etype:has_satCode ?code ; etype:has_isInValley ?valley ; etype:has_weatherPoint ?point .
        ?valley etype:has_name "Comunità della Vallagarina" .
        ?observation etype:has_observedAt ?point ; etype:has_observationType "rain" ; etype:has_date ?date ; etype:has_value ?mm .
        FILTER(?date >= "2026-07-07T00:00:00"^^xsd:dateTime && ?date <= "2026-07-09T00:00:00"^^xsd:dateTime) }
GROUP BY ?code HAVING(SUM(?mm) = 0) ORDER BY ?code
```

30 of the 119 trails of the valley, from E106 to O687.
