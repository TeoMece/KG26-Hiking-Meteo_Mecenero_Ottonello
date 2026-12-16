#!/usr/bin/env python3
"""Entity Definition (Phase 4) - CSV files ready for Karma (2).

Puts together the cleaned datasets of Phase 2, the derived properties (karma_input/), the entity matching (matching/)
and the bridge tables (bridge_tables/), and writes in karma/csv/ one file per EType and one per link table:

  - the first column is `uri`, the others have the names of the properties;
  - a column that links to another entity holds its uri;
  - one row per entity: a place found twice is merged, with the conflict rules of entity_matching.md.

    python3 entity_matching.py && python3 bridge_tables.py   # first
    python3 prepare_karma.py                                  (standard library only)
"""
import csv
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache

from bridge_tables import derived
from entity_matching import HERE, OUT as MATCHES, load, read_csv, replace
from clean_data import osm  # the path is set by entity_matching

OUT = HERE / "karma" / "csv"
BASE = "http://knowdive.disi.unitn.it/hmkg/"  # URI scheme confirmed by the team on 16/12

PLACES = {"TrailPoint": "trail_points", "Landform": "landforms", "ScenicSpot": "scenic_spots", "Shelter": "shelters",
          "FoodPlace": "food_places", "Parking": "parkings", "PublicTransportStop": "public_transport_stops"}
# column of a bridge table -> EType part of the uri; the other columns are values
LINKS = {"pathId": "hikingpath", "route": "hikingpath", "trail": "hikingpath", "trailA": "hikingpath",
         "trailB": "hikingpath", "viaFerrata": "hikingpath", "placeId": "place", "placeA": "place", "placeB": "place",
         "municipality": "municipality", "valley": "valley", "mountainGroup": "mountaingroup"}
# The observations the CQs use (team decision of 16/12): no CQ uses precipitation (rain and snowfall are apart), and
# only CQ8, on the via ferratas, uses the wind gusts and the weather code
OBSERVATIONS = ("snow", "rain", "snowfall", "snow_depth", "cloud_cover", "wind_gust", "weather_code")
ONLY_VIA_FERRATAS = ("wind_gust", "weather_code")
SAMPLE = 100  # rows of every variable in the sample
ROWS = 100_000  # rows of a weather file: Karma loads the whole file in memory, and above this it can run out of it

keys, entities, linked = {}, set(), set()


@lru_cache(maxsize=None)
def uri(etype, key):
    """<BASE><etype>/<key>, the key without accents and with "_" for what is not a letter, a digit, "." or "-".
    The subclasses share the uri of the superclass (hikingpath, place): an entity can be in two of them."""
    if not key:
        return ""
    ascii_key = unicodedata.normalize("NFKD", key).encode("ascii", "ignore").decode()
    u = f"{BASE}{etype}/{re.sub(r'[^A-Za-z0-9.-]+', '_', ascii_key)}"
    assert keys.setdefault(u, key) == key, f"same uri for {key} and {keys[u]}"
    return u


def write(name, rows, entity=True):
    """entity: the rows are entities (one row per uri); otherwise they say something more about known ones."""
    if entity:
        uris = [r["uri"] for r in rows]
        assert len(set(uris)) == len(uris), f"{name}: uri twice"
        entities.update(uris)
    linked.update(v for r in rows for v in r.values() if v and v.startswith(BASE))
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(f"  -> {name}.csv: {len(rows)} rows")


def pick(row, *columns):
    return {c: row[c] or "" for c in columns}


def paths(table, weather):
    derived_of = {r["pathId"]: r for r in derived("routes_derived")}
    osm_name = {f"relation/{e['id']}": e["tags"].get("name", "") for e in osm("osm_hiking_routes.json")}
    geometry = {}

    def rows(file, *columns, more=lambda r: {}):
        for r in read_csv(f"{file}.csv")[1]:
            r = replace(r, table)
            # SAT has no name for 689 trails: the one of the OSM relation, for the 16 that have it
            r["name"] = r["name"] or next((osm_name[o] for o in r["osmId"].split(";") if osm_name.get(o)), "")
            u = uri("hikingpath", r["pathId"])
            geometry[u] = r["geometry"]
            yield {"uri": u, **pick(r, "pathId", *columns), **more(r), "startsAt": uri("place", r["startsAt"]),
                   "endsAt": uri("place", r["endsAt"])}

    def at(r):
        return {"weatherPoint": uri("weatherpoint", weather[r["pathId"]])}

    write("Trail", list(rows("trails", "satCode", "name", "difficulty", "durationOutbound", "durationReturn", "length",
                             "osmAscent", "minAltitude", "maxAltitude", more=at)))
    write("ViaFerrata", list(rows("via_ferratas", "name", "viaFerrataScale", "length", "maxAltitude", more=at)))
    write("Route", list(rows("routes", "name", "length", more=lambda r: pick(
        derived_of[r["pathId"]], "totalDuration", "elevationGain", "maxAltitude", "isMultiDay"))))
    write("HikingPath_geometry", [{"uri": u, "geometry": g} for u, g in geometry.items()], entity=False)


def places(table, weather):
    """One row per place and EType. The place that stays gives position, municipality and Weather Point; its elevation
    is the one of SAT (nearest trail point) when there is one; what it does not have comes from the place it replaces."""
    kept, types = {}, defaultdict(dict)  # dict as an ordered set
    for etype, file in PLACES.items():
        for r in read_csv(f"{file}.csv")[1]:
            place = table.get(r["placeId"], r["placeId"])
            if place == r["placeId"]:
                kept.setdefault(place, r)
            if place == r["placeId"] or etype != "TrailPoint":
                types[etype][place] = None
    with open(MATCHES, encoding="utf-8") as f:
        matches = sorted(csv.DictReader(f), key=lambda m: int(m["metres"]))
    sat = {}
    for m in matches:
        if m["placeId"].startswith("tp:") and m["elevation"] and not m["samePlaceAs"].startswith("tp:"):
            sat.setdefault(m["samePlaceAs"], m["elevation"])
    for m in matches:
        place = kept[m["samePlaceAs"]]
        place["name"] = place["name"] or m["name"]
        place["elevation"] = sat.get(m["samePlaceAs"]) or place["elevation"] or m["elevation"]
    for etype in PLACES:
        rows = []
        for place in types[etype]:
            r = kept[place]
            row = {"uri": uri("place", place), **pick(r, "placeId", "name", "latitude", "longitude", "elevation"),
                   "locatedIn": uri("municipality", r["locatedIn"])}
            if etype not in ("Parking", "PublicTransportStop"):  # no Weather Point, as the teleology says
                row["weatherPoint"] = uri("weatherpoint", weather[place])
            rows.append(row)
        write(etype, rows)


def areas():
    def valley(r):
        return {"isInValley": uri("valley", r["isInValley"])}

    write("Municipality", [{"uri": uri("municipality", r["name"]), **pick(r, "name", "osmId", "latitude", "longitude"),
                            **valley(r)} for r in read_csv("municipalities.csv")[1]])
    write("Valley", [{"uri": uri("valley", r["name"]), **pick(r, "name", "osmId")} for r in read_csv("valleys.csv")[1]])
    groups = sorted({g for r in read_csv("mountain_groups.csv")[1] for g in r["name"].split(", ")})
    write("MountainGroup", [{"uri": uri("mountaingroup", g), "name": g} for g in groups])
    write("WeatherPoint", [{"uri": uri("weatherpoint", r["pointId"]),
                            **pick(r, "pointId", "latitude", "longitude", "elevation", "kind", "snowFieldCode",
                                   "snowFieldName"), **valley(r)} for r in read_csv("weather_points.csv")[1]])


def links():
    for path in sorted((HERE / "bridge_tables").glob("*.csv")):
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        out = [{c: uri(LINKS[c], v) if c in LINKS else v for c, v in r.items()} for r in rows]
        if path.stem.startswith(("kind", "osmId")):  # attributes: the entity is the column `uri`
            out = [dict(zip(("uri", path.stem.split("_")[0]), r.values())) for r in out]
        write(path.stem, out, entity=False)


def journeys(table):
    """CQ9 needs the journeys to the parkings near the start of a via ferrata (or that are the start): the others of
    car_journeys.csv are left out."""
    starts = {table.get(r["startsAt"], r["startsAt"]) for r in read_csv("via_ferratas.csv")[1]}
    near = set(starts)
    with open(HERE / "bridge_tables" / "isNear.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            near |= {r["placeB"]} if r["placeA"] in starts else {r["placeA"]} if r["placeB"] in starts else set()
    write("CarJourney", [{"uri": uri("carjourney", f"{r['from']}_{r['to']}"), "from": uri("municipality", r["from"]),
                          "to": uri("place", r["to"]), "travelTime": r["travelTime"]}
                         for r in read_csv("car_journeys.csv")[1] if r["to"] in near])
    rides = read_csv("public_transport_journeys.csv")[1] + derived("PublicTransportJourney_bus")
    write("PublicTransportJourney", [{"uri": uri("publictransportjourney", f"{r['from']}_{r['to']}"),
                                      "from": uri("place", r["from"]), "to": uri("place", r["to"]),
                                      **pick(r, "travelTime", "transfers")} for r in rides])


def observations(weather):
    """1.6 million rows: for every variable one or more files of at most ROWS rows in karma/csv/weather/ (not in the
    repository, run the script to have them) and a sample with the same columns, to make the model in Karma."""
    (OUT / "weather").mkdir(exist_ok=True)
    for old in (OUT / "weather").glob("WeatherObservation_*.csv"):  # of a run before, with other variables or parts
        old.unlink()
    sample, seen, total, files = [], set(), 0, 0
    via_ferratas = {weather[r["pathId"]] for r in read_csv("via_ferratas.csv")[1]}
    for name in OBSERVATIONS:
        rows = []
        for r in read_csv(f"weather_observations_{name}.csv")[1]:
            if name in ONLY_VIA_FERRATAS and r["observedAt"] not in via_ferratas:
                continue
            point = uri("weatherpoint", r["observedAt"])
            key = f"{point.rsplit('/', 1)[1]}_{r['date'][:10]}_{r['observationType'].replace(' ', '_')}"
            rows.append({"uri": f"{BASE}observation/{key}", **r, "observedAt": point})
            linked.add(point)
            seen.add(key)
        for part, start in enumerate(range(0, len(rows), ROWS), 1):
            path = OUT / "weather" / f"WeatherObservation_{name}_{part}.csv"
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, rows[0].keys())
                w.writeheader()
                w.writerows(rows[start:start + ROWS])
            files += 1
        sample += rows[:SAMPLE]
        total += len(rows)
    assert len(seen) == total, "observation uri twice"
    print(f"  -> weather/: {len(seen)} rows in {files} files")
    write("WeatherObservation_sample", sample)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    table = load()
    weather = {r["pathId"]: r["weatherPoint"] for r in derived("hasWeatherPoint_HikingPath")}
    paths(table, weather)
    places(table, {r["placeId"]: r["weatherPoint"] for r in derived("hasWeatherPoint_Place")})
    areas()
    links()
    journeys(table)
    observations(weather)
    missing = linked - entities
    assert not missing, f"links to entities that are in no file: {sorted(missing)[:5]}"
    print(f"  {len(entities)} entities (observations: sample only), every link leads to one of them")


if __name__ == "__main__":
    main()
