#!/usr/bin/env python3
"""Entity Definition (Phase 4) - bridge tables (4).

A relation with more than one value does not fit in a CSV with one row per entity: it becomes a table with two
columns, one row per link. Reads the cleaned datasets of Phase 2 (the cells with ";"), the derived links of
karma_input/ and matching/place_matches.csv, and writes bridge_tables/<property>.csv. The places are already the ones
that stay after the entity matching, so these files and not the ones of karma_input/ are the links to map in Karma.

    python3 derived_properties.py   # first: it writes karma_input/
    python3 entity_matching.py      # and this one matching/place_matches.csv
    python3 bridge_tables.py        (standard library only)
"""
import csv
from collections import defaultdict
from itertools import combinations

from entity_matching import HERE, load, read_csv, replace, replace_links

OUT = HERE / "bridge_tables"
PLACES = ("trail_points", "landforms", "scenic_spots", "shelters", "food_places", "parkings", "public_transport_stops")


def derived(name):
    with open(HERE / "karma_input" / f"{name}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def split(rows, key, column, separator=";"):
    """One (key, value) for each value of the cell."""
    return [(r[key], v) for r in rows for v in (r[column] or "").split(separator) if v]


def connects_to(trails):
    """Two trails are connected when they share a Place: start, end or intermediate point. Each pair once."""
    at = defaultdict(set)
    for t in trails:
        for place in (t["startsAt"], t["endsAt"], *t["passesThrough"].split(";")):
            at[place].add(t["pathId"])
    at.pop("", None)
    return [pair for ids in at.values() for pair in combinations(sorted(ids), 2)]


def accessed_by(trails, ferratas):
    """A trail gives access to a via ferrata when it ends at, or passes through, the Place where it starts: the rule of
    derived_properties.py, on the places that stay."""
    at = defaultdict(set)
    for t in trails:
        for place in (t["endsAt"], *t["passesThrough"].split(";")):
            at[place].add(t["pathId"])
    at.pop("", None)
    return [(v["pathId"], t) for v in ferratas for t in at.get(v["startsAt"], ()) if t != v["pathId"]]


def main():
    table = load()
    trails, routes, ferratas = ([replace(r, table) for r in read_csv(f"{n}.csv")[1]]
                                for n in ("trails", "routes", "via_ferratas"))
    places = [(f, r) for f in PLACES for r in read_csv(f"{f}.csv")[1]]
    # what a replaced place leaves to the one that stays: not the kind of a trail point, if the other is not one too
    kept = [{**r, "placeId": table.get(r["placeId"], r["placeId"])} for f, r in places
            if f != "trail_points" or table.get(r["placeId"], "tp:").startswith("tp:")]

    trail, route, ferrata = ({r["pathId"] for r in rows} for rows in (trails, routes, ferratas))
    place, path = {r["placeId"] for r in kept}, trail | route | ferrata
    # SAT writes the trails of two or three mountain groups as "MARZÒLA, VIGOLANA": all the names are also there alone
    group = {g for r in read_csv("mountain_groups.csv")[1] for g in r["name"].split(", ")}
    valley, town = ({r["name"] for r in read_csv(f"{n}.csv")[1]} for n in ("valleys", "municipalities"))

    def write(name, columns, known, rows):
        rows = sorted({tuple(r.values()) if isinstance(r, dict) else r for r in rows})
        for i, ids in enumerate(known):
            unknown = {r[i] for r in rows} - ids if ids else set()
            assert not unknown, f"{name}: unknown {columns[i]} {sorted(unknown)[:5]}"
        assert all(a and b and a != b for a, b in rows), f"{name}: empty cell or link to itself"
        with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([columns, *rows])
        print(f"  -> {name}.csv: {len(rows)} rows, {len({r[0] for r in rows})} {columns[0]}")

    OUT.mkdir(exist_ok=True)
    write("composedOf", ("route", "trail"), (route, trail), split(routes, "pathId", "composedOf"))
    write("passesThrough", ("pathId", "placeId"), (trail, place), split(trails, "pathId", "passesThrough"))
    write("crosses", ("pathId", "municipality"), (trail, town), split(trails, "pathId", "crosses"))
    write("connectsTo", ("trailA", "trailB"), (trail, trail), connects_to(trails))
    access = accessed_by(trails, ferratas)
    assert {tuple(r.values()) for r in derived("accessedBy")} <= set(access), "accessedBy: a link of karma_input/ is lost"
    write("accessedBy", ("viaFerrata", "trail"), (ferrata, trail), access)
    write("isNear", ("placeA", "placeB"), (place, place), replace_links(derived("isNear"), table))
    write("passesNear", ("pathId", "placeId"), (trail, place), replace_links(derived("passesNear"), table))
    write("isInValley", ("pathId", "valley"), (path, valley), derived("isInValley"))
    write("isInMountainGroup_HikingPath", ("pathId", "mountainGroup"), (path, group),
          split(trails + ferratas, "pathId", "isInMountainGroup", ", ")
          + split(derived("isInMountainGroup_HikingPath"), "pathId", "mountainGroup", ", "))
    write("isInMountainGroup_Landform", ("placeId", "mountainGroup"), (place, group),
          split(replace_links(derived("isInMountainGroup_Landform"), table), "placeId", "mountainGroup", ", "))
    # attributes with more than one value
    write("kind_Place", ("placeId", "kind"), (place, None), split([r for r in kept if "kind" in r], "placeId", "kind"))
    write("osmId_Place", ("placeId", "osmId"), (place, None), split([r for r in kept if "osmId" in r], "placeId", "osmId"))
    write("osmId_HikingPath", ("pathId", "osmId"), (path, None), split(trails + routes + ferratas, "pathId", "osmId"))


if __name__ == "__main__":
    main()
