#!/usr/bin/env python3
"""Entity Definition (Phase 4) - derived properties of hiking paths and places (3a).

Reads the cleaned datasets of Phase 2 and writes in karma_input/ the properties that no source has:

  isNear.csv          placeA, placeB       Place -> Place (symmetric in the teleology: each pair is written once)
  passesNear.csv      pathId, placeId      Trail -> Place
  accessedBy.csv      viaFerrata, trail    Via Ferrata -> Trail
  routes_derived.csv  pathId, totalDuration, elevationGain, maxAltitude, isMultiDay
  isInValley.csv      pathId, valley       Trail, Route, Via Ferrata -> Valley
  connectsTo.csv      trailA, trailB       Trail -> Trail (symmetric in the teleology: each pair is written once)
  isInMountainGroup_HikingPath.csv  pathId, mountainGroup    Routes and the via ferratas only in OSM (the trails and
                                                             the SAT via ferratas have it in Phase 2)
  isInMountainGroup_Landform.csv    placeId, mountainGroup

The rules are the modelling notes of Phase 3 (hmkg_teleology.owx). Distances are in metres, in EPSG:32632.
The ids are the pathId / placeId of Phase 2: the uri column is added later, with the URI scheme.

    pip install geopandas
    python3 derived_properties.py
"""
import json
from itertools import combinations
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely
import shapely.ops

HERE = Path(__file__).resolve().parent
CLEANED = HERE.parent / "Phase 2 - Language Definition" / "data_layer" / "cleaned"
RAW = HERE.parent / "Phase 1 - Purpose Definition" / "information_gathering" / "raw"
OUT = HERE / "karma_input"
CRS = 32632

# Fixed distance thresholds (m), team decision of 15/12
NEAR_START_M = 500   # isNear, start of a path <-> Parking / Public Transport Stop (at most 1000: car_journeys.csv)
NEAR_END_M = 500     # isNear, end of a trail <-> train station (CQ32)
NEAR_SUMMIT_M = 200  # isNear, peak <-> Shelter: CQ24 asks for the shelters "on the summit"
PASSES_NEAR_M = 200  # passesNear, Trail <-> Place

# isMultiDay: a route longer than 30 km (team decision of 15/12). The rule of Phase 3, more than 8 hours of
# totalDuration, could be applied to 1 route of 146. In the data no route is between 29.8 and 42.2 km long, and the
# 74 routes that are a single stage ("Tappa") are all below.
MULTI_DAY_KM = 30

# totalDuration and elevationGain of a route are in OSM for 1 and 14 routes of 146. They are computed from the SAT
# trails only for the routes made of whole trails: at least 95% of the route is on its trails, and 95% of the trails
# on the route (team decision of 16/12: elsewhere the sum would be wrong, so the cell stays empty).
WHOLE = 0.95
ON_TRACK_M = 40

VALLEY_MIN_M = 50  # isInValley: a path is in a valley when at least 50 m (or half) of its track is inside

# isInMountainGroup (team decision of 15/12): no source gives the area of the mountain groups, only the group of
# every SAT trail. A landform or via ferrata takes the group of the nearest SAT trail, within 1 km; farther it
# stays empty. Check on the SAT trails themselves: see check_groups().
GROUP_MAX_M = 1000
# A route takes the groups of the trails in composedOf; without composedOf, those of the SAT trails it shares at
# least 500 m of track with (the nearest trail would give a long route groups that it only touches).
SHARED_TRACK_M = 50
SHARED_MIN_M = 500

# The place types the CQs use with passesNear. Parkings, stops and trail points are left out (no CQ asks for them).
PASSES_NEAR_FILES = ["landforms", "scenic_spots", "shelters", "food_places"]


def read(name):
    return pd.read_csv(CLEANED / f"{name}.csv")


def places(name):
    d = read(name)
    return gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.longitude, d.latitude), crs=4326).to_crs(CRS)


def paths(name):
    d = read(name)
    return gpd.GeoDataFrame(d.drop(columns="geometry"), geometry=gpd.GeoSeries.from_wkt(d.geometry),
                            crs=4326).to_crs(CRS)


def split(cell):
    return cell.split(";") if isinstance(cell, str) else []


def pairs_within(a, id_a, b, id_b, metres):
    """Every pair (a, b) whose geometries are at most `metres` apart (the same as a buffer of a, but exact)."""
    i, j = b.sindex.query(a.geometry, predicate="dwithin", distance=metres)
    return pd.DataFrame({"a": a[id_a].values[i], "b": b[id_b].values[j]})


def write(name, d):
    d = d.drop_duplicates().sort_values(list(d.columns[:2]))
    d.to_csv(OUT / name, index=False)
    print(f"  -> {name}: {len(d)} rows")
    return d


def is_near(trails, routes, ferratas):
    start_ids = pd.concat([trails.startsAt, routes.startsAt, ferratas.startsAt]).dropna()
    points = places("trail_points")
    starts = points[points.placeId.isin(start_ids)]
    assert len(starts) == start_ids.nunique(), "a startsAt is not in trail_points.csv"
    landforms = places("landforms")
    peaks = landforms[landforms.kind.str.contains("peak")]
    ends = points[points.placeId.isin(trails.endsAt.dropna())]
    stops = places("public_transport_stops")
    stations = stops[stops.kind.str.contains("train station")]
    parts = {
        "start - parking": pairs_within(starts, "placeId", places("parkings"), "placeId", NEAR_START_M),
        "start - public transport stop":
            pairs_within(starts, "placeId", stops, "placeId", NEAR_START_M),
        "end of a trail - train station": pairs_within(ends, "placeId", stations, "placeId", NEAR_END_M),
        "peak - shelter": pairs_within(peaks, "placeId", places("shelters"), "placeId", NEAR_SUMMIT_M)}
    for k, d in parts.items():
        print(f"  isNear {k}: {len(d)} pairs, {d.a.nunique()} places on the left side")
    write("isNear.csv", pd.concat(parts.values()).rename(columns={"a": "placeA", "b": "placeB"}))


def passes_near(trails):
    out = []
    for name in PASSES_NEAR_FILES:
        d = pairs_within(trails, "pathId", places(name), "placeId", PASSES_NEAR_M)
        print(f"  passesNear {name}: {len(d)} pairs, {d.a.nunique()} trails, {d.b.nunique()} places")
        out.append(d)
    write("passesNear.csv", pd.concat(out).rename(columns={"a": "pathId", "b": "placeId"}))


def accessed_by(trails, ferratas):
    """A trail gives access to a via ferrata when it ends at, or passes through, the place where the via
    ferrata starts. The 72 SAT via ferratas are also trails: a path does not give access to itself."""
    reaches = pd.DataFrame([(p, t.pathId) for t in trails.itertuples()
                            for p in [t.endsAt, *split(t.passesThrough)] if isinstance(p, str)],
                           columns=["startsAt", "trail"])
    d = ferratas[["pathId", "startsAt"]].dropna().merge(reaches, on="startsAt")
    d = d[d.pathId != d.trail].rename(columns={"pathId": "viaFerrata"})[["viaFerrata", "trail"]]
    print(f"  accessedBy: {d.viaFerrata.nunique()} of {len(ferratas)} via ferratas have a trail")
    write("accessedBy.csv", d)


def from_whole_trails(trails, routes):
    """{route: (minutes, metres of ascent or None)} of the routes made of whole trails, walked from startsAt to endsAt:
    a trail walked against its own direction counts with durationReturn, and its ascent is not known."""
    by_id, out = trails.set_index("pathId"), {}
    position = places("trail_points").set_index("placeId").geometry
    for r in routes.itertuples():
        track = shapely.line_merge(r.geometry)
        if not split(r.composedOf) or track.geom_type != "LineString":
            continue
        # line_merge can turn the track round: its first point is the end nearer to startsAt (or farther from endsAt)
        first, last = shapely.get_point(track, 0), shapely.get_point(track, -1)
        if isinstance(r.startsAt, str):
            turned = position[r.startsAt].distance(last) < position[r.startsAt].distance(first)
        elif isinstance(r.endsAt, str):
            turned = position[r.endsAt].distance(first) < position[r.endsAt].distance(last)
        else:
            continue  # neither end is known: no direction
        track = track.reverse() if turned else track
        parts = by_id.loc[split(r.composedOf)]
        tracks = parts.geometry.union_all()
        if (track.intersection(tracks.buffer(ON_TRACK_M)).length < WHOLE * track.length
                or tracks.intersection(track.buffer(ON_TRACK_M)).length < WHOLE * tracks.length):
            continue
        ends = [shapely.get_coordinates(g)[[0, -1]] for g in parts.geometry]
        forward = [track.project(shapely.Point(a)) < track.project(shapely.Point(b)) for a, b in ends]
        minutes = [t.durationOutbound if f else t.durationReturn for f, t in zip(forward, parts.itertuples())]
        ascent = parts.osmAscent.sum() if all(forward) and parts.osmAscent.notna().all() else None
        if not pd.isna(minutes).any():
            out[r.pathId] = sum(minutes), ascent
    return out


def routes_derived(trails, routes):
    altitude = trails.set_index("pathId").maxAltitude
    top = routes.composedOf.map(lambda c: max((altitude[p] for p in split(c)), default=None))
    known = routes.maxAltitude.notna() | top.notna()
    assert (top[known] == routes.maxAltitude[known]).all(), "maxAltitude differs from routes.csv"

    whole = from_whole_trails(trails, routes)
    duration = routes.totalDuration.fillna(routes.pathId.map(lambda p: whole.get(p, (None, None))[0]).astype(float))
    gain = routes.elevationGain.fillna(routes.pathId.map(lambda p: whole.get(p, (None, None))[1]).astype(float))
    print(f"  routes made of whole trails: {len(whole)}; totalDuration: {routes.totalDuration.notna().sum()} from OSM, "
          f"{duration.notna().sum()} in all; elevationGain: {routes.elevationGain.notna().sum()} from OSM, "
          f"{gain.notna().sum()} in all")
    multi = routes.geometry.length / 1000 > MULTI_DAY_KM
    stages = routes.name.str.contains("tappa", case=False, na=False)
    print(f"  maxAltitude: {top.notna().sum()} of {len(routes)} routes; isMultiDay: {multi.sum()} true, "
          f"{(~multi).sum()} false; true among the {stages.sum()} single stages: {(multi & stages).sum()}")
    write("routes_derived.csv", pd.DataFrame({"pathId": routes.pathId, "totalDuration": duration.astype("Int64"),
                                              "elevationGain": gain.astype("Int64"), "maxAltitude": top.astype("Int64"),
                                              "isMultiDay": multi.map({True: "true", False: "false"})}))


def valley_areas():
    """The 16 Comunità di Valle as polygons, from the member ways of the OSM boundaries."""
    out = []
    for e in json.loads((RAW / "osm_valley_boundaries.json").read_bytes())["elements"]:
        area = {}
        for role in ("outer", "inner"):
            ways = [shapely.LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
                    for m in e["members"] if m["type"] == "way" and m["role"] == role and m.get("geometry")]
            area[role] = shapely.union_all(list(shapely.ops.polygonize(shapely.union_all(ways)))) if ways else None
        out.append((e["tags"]["name"], area["outer"].difference(area["inner"]) if area["inner"] else area["outer"]))
    d = gpd.GeoDataFrame(out, columns=["valley", "geometry"], crs=4326).to_crs(CRS)
    assert set(d.valley) == set(read("valleys").name), "valley names differ from valleys.csv"
    return d


def is_in_valley(**files):
    areas, out = valley_areas(), []
    for name, d in files.items():
        parts = gpd.overlay(d[["pathId", "geometry"]], areas, how="intersection", keep_geom_type=True)
        inside = parts.geometry.length.groupby([parts.pathId, parts.valley]).sum().rename("m").reset_index()
        half = inside.pathId.map(d.set_index("pathId").geometry.length) / 2
        inside = inside[(inside.m >= VALLEY_MIN_M) | (inside.m >= half)]
        print(f"  isInValley {name}: {inside.pathId.nunique()} of {len(d)}; in more than one valley: "
              f"{(inside.groupby('pathId').size() > 1).sum()}; outside the province: "
              f"{d[~d.pathId.isin(inside.pathId)].name.tolist()}")
        out.append(inside[["pathId", "valley"]])
    write("isInValley.csv", pd.concat(out))


def connects_to(trails):
    """Two trails are connected when they share a trail point: start, end or a point they pass through."""
    at = {}
    for t in trails.itertuples():
        for p in {t.startsAt, t.endsAt, *split(t.passesThrough)}:
            at.setdefault(p, set()).add(t.pathId)
    pairs = {c for ids in at.values() for c in combinations(sorted(ids), 2)}
    print(f"  connectsTo: {len({t for c in pairs for t in c})} of {len(trails)} trails are connected to another")
    write("connectsTo.csv", pd.DataFrame(sorted(pairs), columns=["trailA", "trailB"]))


def nearest_group(trails, geometries):
    """Mountain group of the nearest SAT trail within GROUP_MAX_M, else None."""
    (i, j) = trails.sindex.nearest(geometries, return_all=False, max_distance=GROUP_MAX_M)
    out = [None] * len(geometries)
    for a, b in zip(i, j):
        out[a] = trails.isInMountainGroup.iloc[b]
    return out


def check_groups(trails):
    """Leave-one-out: the group of every trail is guessed from the nearest other trail to its middle point."""
    middle, ok, n = trails.geometry.interpolate(0.5, normalized=True), 0, 0
    for i in trails.index:
        d = trails.geometry.drop(i).distance(middle[i])
        if d.min() <= GROUP_MAX_M:
            n, ok = n + 1, ok + (trails.isInMountainGroup[d.idxmin()] == trails.isInMountainGroup[i])
    print(f"  check on the SAT trails: the nearest other trail within {GROUP_MAX_M} m has the same group for "
          f"{ok} of {n} trails ({ok / n:.0%})")


def mountain_groups(trails, routes, ferratas):
    check_groups(trails)
    osm_only = ferratas[ferratas.isInMountainGroup.isna()]
    rows = [(p, g) for p, g in zip(osm_only.pathId, nearest_group(trails, osm_only.geometry.values)) if g]
    print(f"  via ferratas only in OSM: {len(rows)} of {len(osm_only)}")
    group, with_parts, shared, without = trails.set_index("pathId").isInMountainGroup, 0, 0, 0
    for r in routes.itertuples():
        if parts := split(r.composedOf):
            found, with_parts = {group[p] for p in parts}, with_parts + 1
        else:
            near = r.geometry.buffer(SHARED_TRACK_M)
            t = trails.iloc[trails.sindex.query(near, predicate="intersects")]
            metres = t.geometry.intersection(near).length.groupby(t.isInMountainGroup).sum()
            found, without = set(metres[metres >= SHARED_MIN_M].index), without + 1
            shared += bool(found)
        rows += [(r.pathId, g) for g in found]
    print(f"  routes: {with_parts} from composedOf, {shared} of the other {without} from the shared track")
    paths_ = write("isInMountainGroup_HikingPath.csv", pd.DataFrame(rows, columns=["pathId", "mountainGroup"]))

    landforms = places("landforms")
    landforms["mountainGroup"] = nearest_group(trails, landforms.geometry.values)
    for kind, d in landforms.groupby("kind"):
        print(f"  landforms, {kind}: {d.mountainGroup.notna().sum()} of {len(d)}")
    marks = write("isInMountainGroup_Landform.csv", landforms[["placeId", "mountainGroup"]].dropna())
    assert set(paths_.mountainGroup) | set(marks.mountainGroup) <= set(read("mountain_groups").name)


def main():
    OUT.mkdir(exist_ok=True)
    trails, routes, ferratas = paths("trails"), paths("routes"), paths("via_ferratas")
    print("== isNear"); is_near(trails, routes, ferratas)
    print("== passesNear"); passes_near(trails)
    print("== accessedBy"); accessed_by(trails, ferratas)
    print("== routes: maxAltitude, isMultiDay"); routes_derived(trails, routes)
    print("== isInValley"); is_in_valley(trails=trails, routes=routes, via_ferratas=ferratas)
    print("== connectsTo"); connects_to(trails)
    print("== isInMountainGroup"); mountain_groups(trails, routes, ferratas)


if __name__ == "__main__":
    main()
