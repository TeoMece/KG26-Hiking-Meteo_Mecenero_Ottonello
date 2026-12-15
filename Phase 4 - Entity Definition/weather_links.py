#!/usr/bin/env python3
"""Entity Definition (Phase 4) - hasWeatherPoint (3b).

Reads the cleaned datasets of Phase 2 and writes in karma_input/:

  hasWeatherPoint_HikingPath.csv  pathId, weatherPoint    Trail and Via Ferrata -> Weather Point
  hasWeatherPoint_Place.csv       placeId, weatherPoint   Place -> Weather Point

The Weather Point is the nearest node of the 2.5 km grid (the snow fields are not used for it). As the
teleology says, Routes have none (their weather is read through composedOf), nor have Parkings and Public
Transport Stops. The Weather Observations are already in Phase 2 (weather_observations_*.csv).

    pip install geopandas
    python3 weather_links.py
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

HERE = Path(__file__).resolve().parent
CLEANED = HERE.parent / "Phase 2 - Language Definition" / "data_layer" / "cleaned"
OUT = HERE / "karma_input"
CRS = 32632
STEP_M = 50  # a track is sampled every 50 m

PLACE_FILES = ["trail_points", "landforms", "scenic_spots", "shelters", "food_places"]


def read(name):
    return pd.read_csv(CLEANED / f"{name}.csv")


def to_points(d):
    return gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.longitude, d.latitude), crs=4326).to_crs(CRS)


def write(name, d):
    d.to_csv(OUT / name, index=False)
    print(f"  -> {name}: {len(d)} rows")


def nearest(grid, points):
    """pointId of the grid node nearest to each point, and the distance in metres."""
    (_, j), dist = grid.sindex.nearest(points, return_all=False, return_distance=True)
    return grid.pointId.values[j], dist


def weather_of_paths(grid):
    """One Weather Point per path (hasWeatherPoint is functional): every 50 m of the track takes its nearest
    node, and the path takes the node that covers most of it. For a long track, the node nearest to the line
    could be near one end only."""
    d = pd.concat([read(f)[["pathId", "geometry"]] for f in ("trails", "via_ferratas")])
    d = d.drop_duplicates("pathId")  # the 72 SAT via ferratas are also trails: same entity, same track
    lines = gpd.GeoSeries.from_wkt(d.geometry.values, crs=4326).to_crs(CRS)
    ids, samples = [], []
    for path_id, line in zip(d.pathId, lines):
        for part in shapely.get_parts(line):
            n = int(part.length // STEP_M) + 1
            samples += list(shapely.line_interpolate_point(part, [k * STEP_M for k in range(n)]))
            ids += [path_id] * n
    node, _ = nearest(grid, samples)
    votes = pd.DataFrame({"pathId": ids, "weatherPoint": node}).value_counts().reset_index()
    best = votes.sort_values(["pathId", "count", "weatherPoint"], ascending=[True, False, True])
    write("hasWeatherPoint_HikingPath.csv", best.drop_duplicates("pathId")[["pathId", "weatherPoint"]])


def weather_of_places(grid):
    d = to_points(pd.concat([read(f) for f in PLACE_FILES])
                  .drop_duplicates("placeId"))  # 6 summits are both Landform and ScenicSpot
    node, dist = nearest(grid, d.geometry.values)
    print(f"  places farther than 2.5 km from their node (outside the province): {(dist > 2500).sum()}, "
          f"farthest {dist.max() / 1000:.1f} km")
    write("hasWeatherPoint_Place.csv",
          pd.DataFrame({"placeId": d.placeId.values, "weatherPoint": node}).sort_values("placeId"))


def main():
    OUT.mkdir(exist_ok=True)
    points = read("weather_points")
    grid = to_points(points[points.kind == "model point"]).reset_index(drop=True)
    print(f"== hasWeatherPoint ({len(grid)} grid nodes)")
    weather_of_paths(grid)
    weather_of_places(grid)


if __name__ == "__main__":
    main()
