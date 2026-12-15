#!/usr/bin/env python3
"""Entity Definition (Phase 4) - derived properties of hiking paths and places (3a).

Reads the cleaned datasets of Phase 2 and writes in karma_input/ the properties that no source has:

  isNear.csv          placeA, placeB       Place -> Place (symmetric in the teleology: each pair is written once)
  passesNear.csv      pathId, placeId      Trail -> Place
  accessedBy.csv      viaFerrata, trail    Via Ferrata -> Trail
  routes_derived.csv  pathId, maxAltitude, isMultiDay

The rules are the modelling notes of Phase 3 (hmkg_teleology.owx). Distances are in metres, in EPSG:32632.
The ids are the pathId / placeId of Phase 2: the uri column is added later, with the URI scheme.

    pip install geopandas
    python3 derived_properties.py
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd

HERE = Path(__file__).resolve().parent
CLEANED = HERE.parent / "Phase 2 - Language Definition" / "data_layer" / "cleaned"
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


def routes_derived(trails, routes):
    altitude = trails.set_index("pathId").maxAltitude
    top = routes.composedOf.map(lambda c: max((altitude[p] for p in split(c)), default=None))
    known = routes.maxAltitude.notna() | top.notna()
    assert (top[known] == routes.maxAltitude[known]).all(), "maxAltitude differs from routes.csv"

    multi = routes.geometry.length / 1000 > MULTI_DAY_KM
    stages = routes.name.str.contains("tappa", case=False, na=False)
    print(f"  maxAltitude: {top.notna().sum()} of {len(routes)} routes; isMultiDay: {multi.sum()} true, "
          f"{(~multi).sum()} false; true among the {stages.sum()} single stages: {(multi & stages).sum()}")
    write("routes_derived.csv", pd.DataFrame({"pathId": routes.pathId, "maxAltitude": top.astype("Int64"),
                                              "isMultiDay": multi.map({True: "true", False: "false"})}))


def main():
    OUT.mkdir(exist_ok=True)
    trails, routes, ferratas = paths("trails"), paths("routes"), paths("via_ferratas")
    print("== isNear"); is_near(trails, routes, ferratas)
    print("== passesNear"); passes_near(trails)
    print("== accessedBy"); accessed_by(trails, ferratas)
    print("== routes: maxAltitude, isMultiDay"); routes_derived(trails, routes)


if __name__ == "__main__":
    main()
