"""Phase 2 – Language Definition, data layer: data cleaning and dataset filtering.

Reads the raw files of Phase 1 (information_gathering/raw/) and writes one CSV per entity type in
cleaned/, with the columns named after the terms of "Terms alignment.xlsx" (the Language Resource
Table in this folder). For every source it:
  - renames the fields to the language terms,
  - standardises datatypes and units (see UNITS below),
  - handles missing values (empty cell = unknown),
  - filters out the elements and fields that no concept covers.
Linking entities to each other (spatial joins, weather point of a trail, journeys, ...) is NOT done
here: that is Entity Definition (Phase 4). The exceptions are the links read from the sources
themselves: trail points and junctions of the SAT tracks (startsAt, endsAt, passesThrough), the
trails of an OSM route (composedOf), the agriturismi of the official list found in OSM, and the point
in polygon on the OSM boundaries (locatedIn of the places, isInValley of the municipalities and of the
weather points).

Run:  python3 clean_data.py        (Python >= 3.9, standard library only)
"""
import csv
import html
import io
import json
import math
import re
import statistics
import struct
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE.parent.parent / "Phase 1 - Purpose Definition" / "information_gathering" / "raw"
OUT = HERE / "cleaned"
REPORT = []

# Units of the cleaned numeric columns (also in README.md). Weather observations carry their own
# unit in the `unit` column (snow in cm, precipitation in mm, wind in km/h).
UNITS = {"length": "m", "minAltitude": "m", "maxAltitude": "m", "elevation": "m", "osmAscent": "m",
         "elevationGain": "m", "durationOutbound": "min", "durationReturn": "min", "totalDuration": "min",
         "travelTime": "min"}

# Weather observations follow the terms table: one row per point, day and variable
# (observedAt, date, observationType, value, unit, source).
OBS = ["observedAt", "date", "observationType", "value", "unit", "source"]


def log(*parts):
    line = " ".join(str(p) for p in parts)
    REPORT.append(line)
    print(line)


def write(name, rows, fields):
    OUT.mkdir(exist_ok=True)
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    log(f"  -> {name}: {len(rows)} rows")


def osm(name):
    return json.loads((RAW / name).read_bytes())["elements"]


def text(s):
    """Unescape HTML entities (&quot;), trim and collapse spaces; empty string = missing."""
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


def number(s):
    """'1.234' or '1234 m' or '1234,5' -> float; anything else -> None."""
    s = (s or "").strip().lower().removesuffix("m").strip().replace(",", ".")
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def km_to_m(s):
    """OSM 'distance': the default unit is km ('12.040' = 12.04 km). Explicit 'km' or 'm' are respected."""
    s = (s or "").strip().lower().replace(",", ".")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(km|m)?", s)
    if not m:
        return None
    value, unit = float(m.group(1)), m.group(2) or "km"
    return round(value * 1000) if unit == "km" else round(value)


def hhmm_to_min(s):
    """'02:40' -> 160; '00:00' and anything else -> None (missing)."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", (s or "").strip())
    if not m:
        return None
    minutes = int(m.group(1)) * 60 + int(m.group(2))
    return minutes or None


def aerialway_minutes(s):
    """OSM aerialway:duration is in minutes: '4', '2.66', or 'm:ss' ('6:10' = 6 min 10 s), 'h:mm:ss'."""
    s = (s or "").lower().replace("min", "").strip().replace(",", ".")
    parts = s.split(":")
    try:
        if len(parts) == 1:
            v = float(parts[0])
        elif len(parts) == 2:
            v = int(parts[0]) + int(parts[1]) / 60
        elif len(parts) == 3:
            v = int(parts[0]) * 60 + int(parts[1]) + int(parts[2]) / 60
        else:
            return None
    except ValueError:
        return None
    return round(v, 1) if 0.5 <= v <= 60 else None


def haversine(p, q):
    """Distance in metres between (lat, lon) points."""
    la1, lo1, la2, lo2 = map(math.radians, (*p, *q))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def line_length(points):
    return sum(haversine(a, b) for a, b in zip(points, points[1:]))


def point_seg(p, a, b):
    """Distance and nearest point from p to the segment a-b (planar coordinates in metres)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    q = (a[0] + t * dx, a[1] + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def seg_seg(p1, p2, q1, q2):
    """Distance between the segments p1-p2 and q1-q2 and the contact point: the crossing point, or the
    middle of the two nearest points."""
    d1, d2 = (p2[0] - p1[0], p2[1] - p1[1]), (q2[0] - q1[0], q2[1] - q1[1])
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if den:
        t = ((q1[0] - p1[0]) * d2[1] - (q1[1] - p1[1]) * d2[0]) / den
        u = ((q1[0] - p1[0]) * d1[1] - (q1[1] - p1[1]) * d1[0]) / den
        if 0 <= t <= 1 and 0 <= u <= 1:
            return 0.0, (p1[0] + t * d1[0], p1[1] + t * d1[1])
    best = None
    for p, a, b in ((p1, q1, q2), (p2, q1, q2), (q1, p1, p2), (q2, p1, p2)):
        d, q = point_seg(p, a, b)
        if best is None or d < best[0]:
            best = (d, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2))
    return best


def wkt_line(lines):
    """lines = list of [(lat, lon), ...]; WKT uses 'lon lat'."""
    parts = ["(" + ", ".join(f"{lon} {lat}" for lat, lon in pts) + ")" for pts in lines]
    return f"LINESTRING {parts[0]}" if len(parts) == 1 else f"MULTILINESTRING ({', '.join(parts)})"


def utm32_to_wgs84(easting, northing):
    """UTM zone 32N (ETRS89 ~ WGS84) -> (lat, lon), Snyder's inverse formulas (error < 1 m)."""
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    x, y = easting - 500000.0, northing
    mu = y / k0 / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
           + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
           + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2
    r = a * (1 - e2) / (1 - e2 * math.sin(phi) ** 2) ** 1.5
    d = x / (n * k0)
    lat = phi - (n * math.tan(phi) / r) * (d ** 2 / 2 - (5 + 3 * t + 10 * c - 4 * c ** 2 - 9 * ep2) * d ** 4 / 24
                                           + (61 + 90 * t + 298 * c + 45 * t ** 2 - 252 * ep2 - 3 * c ** 2) * d ** 6 / 720)
    lon = math.radians(9) + (d - (1 + 2 * t + c) * d ** 3 / 6
                             + (5 - 2 * c + 28 * t - 3 * c ** 2 + 8 * ep2 + 24 * t ** 2) * d ** 5 / 120) / math.cos(phi)
    return round(math.degrees(lat), 7), round(math.degrees(lon), 7)


def norm_name(s):
    """Key used to match municipality names across sources: SAT writes 'MALÈ', 'VIGNOLA-FALESINA',
    OSM 'Malé', 'Vignola Falesina'. Upper case, no accents, '-' = space, one space."""
    s = unicodedata.normalize("NFKD", text(s).replace("’", "'"))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).upper()
    return re.sub(r"[\s\-]+", " ", s).strip()


# municipalities merged into another one: SAT still uses the old name
MERGED = {"FAEDO": "San Michele all'Adige"}  # merged on 1 January 2020


def point(e):
    """(lat, lon) of an OSM element: the node itself or the centre returned by Overpass."""
    if "lat" in e:
        return e["lat"], e["lon"]
    if "center" in e:
        return e["center"]["lat"], e["center"]["lon"]
    return None


def place_row(e):
    lat, lon = point(e)
    t = e["tags"]
    ele = number(t.get("ele"))  # ele=0 is a placeholder (the lowest point of Trentino is about 65 m): missing
    return {"placeId": f"osm:{e['type']}/{e['id']}", "osmId": f"{e['type']}/{e['id']}", "name": text(t.get("name")),
            "latitude": lat, "longitude": lon, "elevation": round(ele) if ele else None}


PLACE = ["placeId", "osmId", "name", "latitude", "longitude", "elevation"]


# ---------------------------------------------------------------- municipalities, valleys
def clean_areas():
    log("\n== Municipalities and valleys (OSM boundaries, osm_places.json)")
    centres = {norm_name(e["tags"].get("name")): (e["lat"], e["lon"]) for e in osm("osm_places.json")}
    rows, by_key = [], {}
    for e in osm("osm_municipality_boundaries.json"):
        t = e["tags"]
        centre = next(((m["lat"], m["lon"]) for m in e.get("members", [])
                       if m["type"] == "node" and m.get("role") == "admin_centre" and "lat" in m), None)
        how = "admin_centre"
        if centre is None and norm_name(t.get("name")) in centres:
            centre, how = centres[norm_name(t.get("name"))], "place node"
        if centre is None:
            b = e["bounds"]
            centre, how = ((b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2), "bounding box"
        rows.append({"name": text(t.get("name")), "osmId": f"relation/{e['id']}",
                     "latitude": round(centre[0], 7), "longitude": round(centre[1], 7), "centreFrom": how})
        # bilingual names ('Lusérn - Luserna', 'Fierozzo - Vlarotz'): every part is a key, and name:it too
        for variant in (t.get("name"), t.get("name:it"), *re.split(r"\s+-\s+", t.get("name", ""))):
            if variant:
                by_key.setdefault(norm_name(variant), text(t.get("name")))
    log("  centre taken from:", dict(Counter(r["centreFrom"] for r in rows)))
    write("municipalities.csv", sorted(rows, key=lambda r: r["name"]),
          ["name", "osmId", "latitude", "longitude"])
    valleys = [{"name": text(e["tags"].get("name")), "osmId": f"relation/{e['id']}"} for e in osm("osm_valley_boundaries.json")]
    write("valleys.csv", sorted(valleys, key=lambda r: r["name"]), ["name", "osmId"])
    return by_key


# ---------------------------------------------------------------- SAT trails
def read_sat():
    kml = zipfile.ZipFile(RAW / "sat_sentieri.kml.zip").read("sentieri_tratte.kml").decode("utf-8")
    recs = []
    for pm in kml.split("<Placemark")[1:]:
        d = dict(re.findall(r'<SimpleData name="([^"]+)">([^<]*)</SimpleData>', pm))
        coords = re.search(r"<coordinates>\s*(.*?)\s*</coordinates>", pm, re.S).group(1).split()
        d["points"] = [(float(c.split(",")[1]), float(c.split(",")[0])) for c in coords]  # (lat, lon)
        recs.append(d)
    return recs


# ---------------------------------------------------------------- trail network: trail points, junctions
SNAP_M = 5  # two SAT tracks (or a track and a point) closer than this touch (Identifying attributes: 5 m snap)


def trail_network(trails, tracks, points, names_at):
    """Trail points of the SAT network, kind and passesThrough.

    trails: the rows of trails.csv (startsAt / endsAt are changed, passesThrough is added);
    tracks: satCode -> [(lat, lon), ...]; points: placeId -> start / end point with its SAT elevations;
    names_at: placeId -> Counter of the SAT names of that point.
    - Contacts: the segments of two different tracks closer than SNAP_M. Consecutive contacts along a
      track are one contact; if they are spread over more than 2 * SNAP_M the two tracks share a stretch,
      and its two ends (where they join and where they part) are the contacts.
    - The start / end points and the contacts closer than SNAP_M are one trail point: the start / end
      point used by most trails gives the position, otherwise the mean of the contacts.
    - kind: "named point" for the start / end of a trail, "junction" where two or more tracks meet.
    - passesThrough: the trail points on a track (within SNAP_M), start and end excluded, in track order.
    Returns the rows of trail_points.csv."""
    kx, ky = 111320 * math.cos(math.radians(46.0)), 110574.0  # metres per degree around Trentino
    xy = {code: [(lon * kx, lat * ky) for lat, lon in pts] for code, pts in tracks.items()}
    cell = 25.0
    grid = defaultdict(list)  # cell -> (satCode, segment index), each segment in every cell its box + SNAP_M touches
    for code, pts in xy.items():
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            for gx in range(int((min(a[0], b[0]) - SNAP_M) // cell), int((max(a[0], b[0]) + SNAP_M) // cell) + 1):
                for gy in range(int((min(a[1], b[1]) - SNAP_M) // cell), int((max(a[1], b[1]) + SNAP_M) // cell) + 1):
                    grid[(gx, gy)].append((code, i))

    # contacts between two tracks
    seen, contacts = set(), defaultdict(list)  # (A, B) -> [(segment of A, segment of B, distance, point)]
    for entries in grid.values():
        for n, (a, i) in enumerate(entries):
            for b, j in entries[n + 1:]:
                if a == b:
                    continue
                key = (a, i, b, j) if a < b else (b, j, a, i)
                if key not in seen:
                    seen.add(key)
                    a2, i2, b2, j2 = key
                    d, p = seg_seg(xy[a2][i2], xy[a2][i2 + 1], xy[b2][j2], xy[b2][j2 + 1])
                    if d <= SNAP_M:
                        contacts[(a2, b2)].append((i2, j2, d, p))
    cands, kinds = [], Counter()  # (x, y, A, B)
    for (a, b), cs in sorted(contacts.items()):
        cs.sort()
        runs = [[cs[0]]]
        for c in cs[1:]:
            if c[0] - runs[-1][-1][0] <= 2:  # a gap of up to two segments of A is still the same contact
                runs[-1].append(c)
            else:
                runs.append([c])
        for r in runs:
            first, last = r[0][3], r[-1][3]
            if math.dist(first, last) <= 2 * SNAP_M:
                p = min(r, key=lambda c: c[2])[3]
                cands.append((*p, a, b))
                kinds["point contacts"] += 1
            else:
                cands += [(*first, a, b), (*last, a, b)]
                kinds["shared stretches"] += 1
    log(f"  junctions: {len(contacts)} pairs of SAT tracks touch (within {SNAP_M} m): {dict(kinds)}")

    # start / end points and contacts within SNAP_M -> one trail point
    items = [(p["longitude"] * kx, p["latitude"] * ky, pid) for pid, p in points.items()]
    items += [(x, y, None) for x, y, _, _ in cands]  # item len(points) + n is the contact cands[n]
    parent = list(range(len(items)))

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    near = defaultdict(list)
    for k, (x, y, _) in enumerate(items):
        near[(int(x // SNAP_M), int(y // SNAP_M))].append(k)
    for k, (x, y, _) in enumerate(items):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for m in near[(int(x // SNAP_M) + dx, int(y // SNAP_M) + dy)]:
                    if m > k and math.dist(items[m][:2], (x, y)) <= SNAP_M:
                        parent[root(m)] = root(k)
    groups = defaultdict(list)
    for k in range(len(items)):
        groups[root(k)].append(k)

    uses = Counter(p for t in trails for p in (t["startsAt"], t["endsAt"]))
    owners = defaultdict(set)
    for t in trails:
        owners[t["startsAt"]].add(t["satCode"])
        owners[t["endsAt"]].add(t["satCode"])
    rows, new_id, widest, merged, conflicts = [], {}, 0.0, [], 0
    for ks in groups.values():
        widest = max(widest, max(math.dist(items[k][:2], items[m][:2]) for k in ks for m in ks))
        ends = sorted((items[k][2] for k in ks if items[k][2]), key=lambda pid: (-uses[pid], pid))
        touch = {s for k in ks if items[k][2] is None for s in cands[k - len(points)][2:]}
        touch |= {s for pid in ends for s in owners[pid]}
        if ends:
            pid = ends[0]
            row = {"placeId": pid, "latitude": points[pid]["latitude"], "longitude": points[pid]["longitude"]}
            names = sum((names_at[e] for e in ends), Counter()).most_common()
            row["name"] = names[0][0] if names else ""
            conflicts += len(names) > 1
            row["elevation"] = round(statistics.median([v for e in ends for v in points[e]["elevations"]]))
            if len(ends) > 1:
                merged.append(ends)
        else:  # a junction in the middle of the tracks: no name, and no elevation (the SAT tracks have none)
            x = statistics.fmean(items[k][0] for k in ks)
            y = statistics.fmean(items[k][1] for k in ks)
            lat, lon = round(y / ky, 7), round(x / kx, 7)
            pid = f"tp:{lat:.5f},{lon:.5f}"
            assert pid not in points, f"junction id {pid} is also a start / end point"
            row = {"placeId": pid, "latitude": lat, "longitude": lon, "name": "", "elevation": None}
        pxy = (row["longitude"] * kx, row["latitude"] * ky)
        gc = (int(pxy[0] // cell), int(pxy[1] // cell))
        touch |= {code for code, i in grid[gc] if point_seg(pxy, xy[code][i], xy[code][i + 1])[0] <= SNAP_M}
        row["kind"] = ";".join(k for k, ok in (("junction", len(touch) >= 2), ("named point", bool(ends))) if ok)
        row["touch"] = touch
        for e in ends:
            new_id[e] = pid
        rows.append(row)
    assert widest <= 2 * SNAP_M, f"a trail point groups positions {widest:.1f} m apart"
    assert len({r["placeId"] for r in rows}) == len(rows), "duplicate trail point ids"

    # start / end of the trails after merging, and the trail points along each track
    links, farthest = 0, 0.0
    through = defaultdict(list)
    for r in rows:
        for code in r["touch"]:
            through[code].append(r)
    for t in trails:
        t["startsAt"], t["endsAt"] = new_id[t["startsAt"]], new_id[t["endsAt"]]
        pts, on = xy[t["satCode"]], []
        for r in through[t["satCode"]]:
            if r["placeId"] in (t["startsAt"], t["endsAt"]):
                continue
            pxy = (r["longitude"] * kx, r["latitude"] * ky)
            best = None  # nearest segment of the track: its index and the distance along it give the order
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                d, q = point_seg(pxy, a, b)
                if best is None or d < best[0]:
                    best = (d, i, q)
            d, i, q = best
            farthest = max(farthest, d)
            on.append((i, math.dist(pts[i], q), r["placeId"]))
        t["passesThrough"] = ";".join(pid for _, _, pid in sorted(on))
        links += len(on)
    assert farthest <= 2 * SNAP_M, f"a trail point of passesThrough is {farthest:.1f} m from the track"
    kc = Counter(r["kind"] for r in rows)
    log(f"  start / end points closer than {SNAP_M} m merged: {len(merged)} groups {merged}")
    log(f"  trail points: {len(rows)} = {len(points) - sum(len(m) - 1 for m in merged)} start / end points + "
        f"{sum(1 for r in rows if r['placeId'] not in points)} junctions in the middle of the tracks; kind: {dict(kc)}; "
        f"widest group {widest:.1f} m; points with different SAT names: {conflicts} (most frequent name kept)")
    log(f"  passesThrough: {links} links in {sum(1 for t in trails if t['passesThrough'])} of {len(trails)} trails; "
        f"farthest trail point from its track {farthest:.1f} m")
    return rows


def clean_trails(municipality_by_key):
    log("\n== Trails (SAT catalogue + OSM route=hiking matched on reg_ref)")
    sat = read_sat()
    rels = [e for e in osm("osm_hiking_routes.json") if e["type"] == "relation"]
    by_regref = defaultdict(list)
    for r in rels:
        if r["tags"].get("reg_ref"):
            by_regref[r["tags"]["reg_ref"].strip().upper()].append(r)

    # duplicates: same code twice in the catalogue
    groups = defaultdict(list)
    for d in sat:
        groups[d["numero"]].append(d)
    kept = []
    for code, ds in groups.items():
        if len(ds) == 1:
            kept.append(ds[0])
            continue
        same = all(x == ds[0] for x in ds[1:])
        osm_len = [km_to_m(r["tags"].get("distance")) for r in by_regref.get(code, []) if r["tags"].get("distance")]
        if same:
            choice, why = ds[0], "identical copies"
        elif osm_len:
            choice = min(ds, key=lambda x: abs(int(x["lun_planim"]) - osm_len[0]))
            why = f"different tracks ({', '.join(x['lun_planim'] + ' m' for x in ds)}); kept the one closest to the OSM distance {osm_len[0]} m"
        else:
            choice, why = ds[0], "different tracks, no OSM distance: kept the first"
        kept.append(choice)
        log(f"  duplicate {code}: {why}")

    # unit check: SAT inclined length >= planimetric length, both in metres
    bad = [d["numero"] for d in kept if int(d["lun_inclin"]) < int(d["lun_planim"])]
    assert not bad, f"lun_inclin < lun_planim for {bad}"
    # unit check: lun_planim (m) must match the length measured on the track geometry
    off = [d["numero"] for d in kept
           if abs(int(d["lun_planim"]) - line_length(d["points"])) > max(200, 0.15 * line_length(d["points"]))]
    log(f"  unit check, SAT lun_planim (m) vs length of the track: {len(kept) - len(off)} of {len(kept)} agree (within 15% or 200 m)")
    assert len(off) <= 0.01 * len(kept), f"lun_planim does not match the tracks: {off}"

    trails, points, names_at, tracks = [], {}, defaultdict(Counter), {}
    unmatched_mun, merged_used, ascent_conflicts, ret_missing = Counter(), Counter(), [], []
    ratio_len, ratio_asc, ascent_low = [], [], []
    for d in sorted(kept, key=lambda x: x["numero"]):
        code = d["numero"]
        matches = by_regref.get(code, [])
        ascents = {round(a) for a in (number(r["tags"].get("ascent")) for r in matches) if a is not None}
        if len(ascents) > 1:
            ascent_conflicts.append(code)
        length = int(d["lun_planim"])  # map length, like OSM distances and geometries (lun_inclin is the slope length)
        for r in matches:  # cross-check of units: OSM distance (km) vs SAT length (m)
            km = km_to_m(r["tags"].get("distance"))
            if km:
                ratio_len.append(km / length)
        if len(ascents) == 1:
            ratio_asc.append((next(iter(ascents)), int(d["quota_max"]) - int(d["quota_min"])))
        # impossible: the ascent cannot be less than the climb from the start to the end (tolerance 20% and 30 m)
        climb = int(d["quota_fine"]) - int(d["quota_iniz"])
        if len(ascents) == 1 and next(iter(ascents)) < min(0.8 * climb, climb - 30):
            ascent_low.append(f"{code} ({next(iter(ascents))} m for {climb})")
            ascents = set()
        crosses = []
        for c in d["comuni_toc"].split(","):
            if not text(c):
                continue
            # whole name, then the Italian part of a bilingual name ('CANAZEI-CIANACEI'), then merged municipalities
            found = next((municipality_by_key[k] for k in (norm_name(c), norm_name(c.split("-")[0]))
                          if k in municipality_by_key), MERGED.get(norm_name(c)))
            if found and norm_name(c) in MERGED:
                merged_used[text(c)] += 1
            crosses.append(found or text(c))
            if not found:
                unmatched_mun[text(c)] += 1
        ends = []
        for (lat, lon), name, ele in ((d["points"][0], d["loc_inizio"], d["quota_iniz"]),
                                      (d["points"][-1], d["loc_fine"], d["quota_fine"])):
            lat, lon = round(lat, 7), round(lon, 7)  # the id is built from the coordinates written in the file
            pid = f"tp:{lat:.5f},{lon:.5f}"  # same position (within ~1 m) = same id; trail_network merges up to SNAP_M
            points.setdefault(pid, {"placeId": pid, "latitude": lat, "longitude": lon, "elevations": []})
            points[pid]["elevations"].append(int(ele))
            if text(name):
                names_at[pid][text(name)] += 1
            ends.append(pid)
        if hhmm_to_min(d["t_ritorno"]) is None:
            ret_missing.append(code)
        tracks[code] = d["points"]
        trails.append({
            "pathId": f"sat:{code}", "satCode": code, "osmId": ";".join(f"relation/{r['id']}" for r in matches), "name": text(d["denominaz"]),
            "difficulty": d["difficolta"], "durationOutbound": hhmm_to_min(d["t_andata"]),
            "durationReturn": hhmm_to_min(d["t_ritorno"]), "length": length,
            "osmAscent": next(iter(ascents)) if len(ascents) == 1 else None,
            "minAltitude": int(d["quota_min"]), "maxAltitude": int(d["quota_max"]),
            "isInMountainGroup": text(d["gr_mont"]), "crosses": ";".join(crosses),
            "startsAt": ends[0], "endsAt": ends[1], "geometry": wkt_line([d["points"]])})

    med = statistics.median(ratio_len)
    within = sum(0.7 <= x <= 1.4 for x in ratio_len) / len(ratio_len)
    log(f"  unit check, OSM distance (km→m) / SAT length (m): median {med:.3f}, {within:.0%} of {len(ratio_len)} pairs within 0.7–1.4")
    assert 0.9 <= med <= 1.1, "OSM distance and SAT length disagree: unit error?"
    ok_asc = sum(a >= 0.8 * span for a, span in ratio_asc) / len(ratio_asc)
    log(f"  unit check, OSM ascent (m) >= 0.8 × (maxAltitude − minAltitude): {ok_asc:.0%} of {len(ratio_asc)} trails")
    log(f"  trails with an OSM relation: {sum(1 for t in trails if t['osmId'])} of {len(trails)}; "
        f"with osmAscent: {sum(1 for t in trails if t['osmAscent'] is not None)}; ascent conflicts left empty: {ascent_conflicts}")
    log(f"  osmAscent lower than the climb from the start to the end, left empty: {len(ascent_low)}: {', '.join(ascent_low)}")
    log(f"  durationReturn missing ('00:00' in SAT): {ret_missing}")
    log(f"  empty name: {sum(1 for t in trails if not t['name'])}")
    log(f"  municipality names not found in OSM (kept as written): {dict(unmatched_mun) or 'none'}")
    log(f"  old names of merged municipalities replaced: {dict(merged_used) or 'none'} -> {MERGED}")
    tp = trail_network(trails, tracks, points, names_at)
    write("trails.csv", trails, ["pathId", "satCode", "osmId", "name", "difficulty", "durationOutbound", "durationReturn",
                                 "length", "osmAscent", "minAltitude", "maxAltitude", "isInMountainGroup", "crosses",
                                 "startsAt", "endsAt", "passesThrough", "geometry"])
    write("trail_points.csv", sorted(tp, key=lambda r: r["placeId"]),
          ["placeId", "name", "latitude", "longitude", "elevation", "kind"])
    groups = sorted({t["isInMountainGroup"] for t in trails if t["isInMountainGroup"]})
    write("mountain_groups.csv", [{"name": g} for g in groups], ["name"])
    return rels, {t["satCode"]: t["osmId"] for t in trails}, {t["satCode"]: t["maxAltitude"] for t in trails}


# ---------------------------------------------------------------- OSM routes
def clean_routes(rels, trail_rels, trail_max_alt):
    """trail_rels: satCode -> the OSM relations matched to that SAT trail ('relation/1;relation/2').
    trail_max_alt: satCode -> maxAltitude of the SAT trail (maxAltitude of a route = the highest of its trails)."""
    log("\n== Routes (OSM route=hiking, network rwn/nwn/iwn)")
    by_id = {r["id"]: r for r in rels}

    def ways(r, seen):
        """OSM ways of a relation, also those of its member relations (the stages of a long route)."""
        seen.add(r["id"])
        out = set()
        for m in r.get("members", []):
            if m["type"] == "way":
                out.add(m["ref"])
            elif m["type"] == "relation" and m["ref"] in by_id and m["ref"] not in seen:
                out |= ways(by_id[m["ref"]], seen)
        return out
    trail_ways = {code: set().union(*(ways(by_id[int(i.split("/")[1])], set()) for i in ids.split(";")))
                  for code, ids in trail_rels.items() if ids}
    trail_ways = {code: w for code, w in trail_ways.items() if w}
    rows, dropped = [], Counter()
    for r in rels:
        t = r["tags"]
        net = t.get("network")
        if net not in ("rwn", "nwn", "iwn"):
            dropped["trail-level relation matched to SAT" if t.get("reg_ref", "").strip().upper() in trail_rels
                    else f"network={net}, not matched to a SAT trail"] += 1
            continue
        # composedOf: the SAT trails with at least half of their OSM ways in the route
        route_ways = ways(r, set())
        parts = sorted(code for code, w in trail_ways.items() if len(w & route_ways) >= len(w) / 2)
        length = km_to_m(t.get("distance"))
        rows.append({"pathId": f"osm:relation/{r['id']}", "osmId": f"relation/{r['id']}", "name": text(t.get("name")),
                     "length": length, "totalDuration": hhmm_to_min(t.get("duration")),
                     "elevationGain": round(number(t["ascent"])) if number(t.get("ascent")) is not None else None,
                     # no DEM (decision of 02/12): the highest maxAltitude of the SAT trails the route is made of
                     "maxAltitude": max((trail_max_alt[c] for c in parts if trail_max_alt.get(c) is not None), default=None),
                     "composedOf": ";".join(f"sat:{code}" for code in parts)})
    log("  relations not kept as Route:", dict(dropped))
    long = [(r["name"], r["length"]) for r in rows if r["length"] and r["length"] > 300000]
    log(f"  routes with length > 300 km (OSM 'distance' of the whole long-distance path, kept): {long}")
    log(f"  with length: {sum(1 for r in rows if r['length'])}, totalDuration: {sum(1 for r in rows if r['totalDuration'])}, "
        f"elevationGain: {sum(1 for r in rows if r['elevationGain'] is not None)}, "
        f"maxAltitude (from the trails): {sum(1 for r in rows if r['maxAltitude'] is not None)}, "
        f"composedOf (SAT trails with >= half of their OSM ways in the route): {sum(1 for r in rows if r['composedOf'])}, "
        f"{sum(len(r['composedOf'].split(';')) for r in rows if r['composedOf'])} links")
    write("routes.csv", rows, ["pathId", "osmId", "name", "length", "totalDuration", "elevationGain", "maxAltitude",
                               "composedOf"])


# ---------------------------------------------------------------- via ferratas
# OSM via_ferrata_scale -> SAT grade. The OSM wiki (Key:via_ferrata_scale) gives the Italian grades
# 0 F, 1 PD, 2 PD, 3 D, 4 TD, 5 ED, 6 ED; SAT has F / PD / D / MD, so TD and ED become MD (its top grade).
SAT_GRADE = {"0": "F", "1": "PD", "2": "PD", "3": "D", "4": "MD", "5": "MD", "6": "MD"}


def near(a, b, metres=100):
    """True if some vertex of line a is within `metres` of some vertex of line b (points are (lat, lon))."""
    m = 0.0015  # ~110-170 m in degrees: bounding-box test first, it is much faster
    if (max(p[0] for p in a) + m < min(p[0] for p in b) or max(p[0] for p in b) + m < min(p[0] for p in a)
            or max(p[1] for p in a) + m < min(p[1] for p in b) or max(p[1] for p in b) + m < min(p[1] for p in a)):
        return False
    return any(haversine(p, q) <= metres for p in a for q in b)


def clean_via_ferratas():
    log("\n== Via ferratas (SAT EEA segments as main source + OSM via ferratas not in SAT; team decision 27/11)")
    els = osm("osm_via_ferrata.json")
    ways = {e["id"]: e for e in els if e["type"] == "way"}
    rels = [e for e in els if e["type"] == "relation"]
    geom = {i: [(p["lat"], p["lon"]) for p in w["geometry"]] for i, w in ways.items()}
    rows, used = [], set()
    for r in rels:
        member_ways = [m["ref"] for m in r["members"] if m["type"] == "way"]
        lines = [geom[i] if i in geom else [(p["lat"], p["lon"]) for p in m["geometry"]]
                 for i, m in ((m["ref"], m) for m in r["members"] if m["type"] == "way")]
        used.update(member_ways)
        scale = r["tags"].get("via_ferrata_scale") or next((ways[i]["tags"].get("via_ferrata_scale") for i in member_ways
                                                             if i in ways and ways[i]["tags"].get("via_ferrata_scale")), "")
        rows.append({"osmId": f"relation/{r['id']}", "name": text(r["tags"].get("name")), "viaFerrataScale": scale,
                     "length": round(sum(line_length(l) for l in lines)), "geometry": wkt_line(lines),
                     "pts": [p for l in lines for p in l]})
    # ways not in a relation are pieces of a ferrata split in OSM: named ways are merged by name,
    # unnamed ways when they share an end point
    free = [i for i in ways if i not in used]
    parent = {i: i for i in free}

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    def union(ids):
        for i in ids[1:]:
            parent[root(i)] = root(ids[0])
    by_name, ends = defaultdict(list), defaultdict(list)
    for i in free:
        name = text(ways[i]["tags"].get("name"))
        if name:
            by_name[name].append(i)
        else:
            for p in (geom[i][0], geom[i][-1]):
                ends[(round(p[0], 6), round(p[1], 6))].append(i)
    for ids in (*by_name.values(), *ends.values()):
        union(ids)
    comps = defaultdict(list)
    for i in free:
        comps[root(i)].append(i)
    for ids in comps.values():
        ids.sort()
        first = ways[ids[0]]["tags"]
        rows.append({"osmId": f"way/{ids[0]}", "name": text(first.get("name")),
                     "viaFerrataScale": next((ways[i]["tags"]["via_ferrata_scale"] for i in ids if ways[i]["tags"].get("via_ferrata_scale")), ""),
                     "length": round(sum(line_length(geom[i]) for i in ids)),
                     "geometry": wkt_line([geom[i] for i in ids]), "pts": [p for i in ids for p in geom[i]]})
    log(f"  OSM: {len(rels)} relations + {len(free)} free ways grouped into {len(comps)} pieces = {len(rows)} OSM via ferratas")

    # SAT EEA segments are the main source; an OSM via ferrata within 100 m of one is the same via ferrata
    sat = sorted((d for d in read_sat() if d["difficolta"].startswith("EEA")), key=lambda d: d["numero"])
    assert len({d["numero"] for d in sat}) == len(sat), "duplicate SAT codes among the via ferratas"
    matched, only_osm = defaultdict(list), []
    for r in rows:
        hits = [d["numero"] for d in sat if near(r["pts"], d["points"])]
        for code in hits:
            matched[code].append(r["osmId"])
        if not hits:
            only_osm.append(r)
    # key pathId: sat:<SAT code> for the SAT rows, osm:<type>/<id> for the OSM-only rows (Identifying attributes);
    # viaFerrataScale is the SAT grade (F, PD, D, MD)
    out = [{"pathId": f"sat:{d['numero']}", "osmId": ";".join(matched[d["numero"]]),
            "name": text(d["denominaz"]), "viaFerrataScale": d["difficolta"].removeprefix("EEA-"), "length": int(d["lun_planim"]),
            "minAltitude": int(d["quota_min"]), "maxAltitude": int(d["quota_max"]), "isInMountainGroup": text(d["gr_mont"]),
            "durationOutbound": hhmm_to_min(d["t_andata"]), "source": "SAT", "geometry": wkt_line([d["points"]])}
           for d in sat]
    for r in only_osm:
        out.append({**r, "pathId": f"osm:{r['osmId']}", "viaFerrataScale": SAT_GRADE.get(r["viaFerrataScale"][:1], ""),
                    "source": "OSM"})
    log(f"  SAT: {len(sat)} EEA segments, {sum(1 for d in sat if matched[d['numero']])} with an OSM via ferrata within 100 m")
    log(f"  OSM via ferratas already in SAT (filtered out, id kept in osmId of the SAT row): {len(rows) - len(only_osm)}; "
        f"only in OSM (added): {len(only_osm)}, of which named {sum(1 for r in only_osm if r['name'])}, "
        f"with a scale converted to the SAT grade {sum(1 for r in out if r['source'] == 'OSM' and r['viaFerrataScale'])}")
    lengths = [r["length"] for r in out]
    log(f"  via ferratas: {len(out)}; length min/median/max: {min(lengths)}/{round(statistics.median(lengths))}/{max(lengths)} m")
    # satCode and source only build pathId; minAltitude and durationOutbound are not in the teleology
    write("via_ferratas.csv", out, ["pathId", "osmId", "name", "viaFerrataScale", "length", "maxAltitude",
                                    "isInMountainGroup", "geometry"])


# ---------------------------------------------------------------- start / end of via ferratas and routes
def read_csv(name):
    with open(OUT / name, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


ROUTE_ROLES = ("", "main", "forward", "backward")  # members of a route relation that are the route itself


def path_ends():
    """startsAt / endsAt of the via ferratas and of the routes, as trail points, and the geometry of the routes.
    - SAT via ferratas: those of the same entity in trails.csv.
    - OSM-only via ferratas: the free ends of the OSM geometry (the ends that are not shared by two pieces).
      OSM gives no direction: startsAt is the free end that comes first in the geometry (it can be the top),
      endsAt the other one; endsAt is empty when the pieces have more than two free ends (no single line).
    - Routes (osm_route_geometry.json): the member ways with role ROUTE_ROLES, also those of the stages,
      joined in member order. A route relation lists its ways from the start, so startsAt is the free end
      that comes first and endsAt the other one (empty with more than two free ends). An end outside the
      province is not a place of the data: empty.
    A point within SNAP_M of a trail point is that trail point; otherwise it is a new trail point, without
    name and elevation, and a SAT track within SNAP_M of it passes through it. kind follows trail_network:
    "named point" at the start / end of a trail, via ferrata or route, "junction" where two or more trails
    or via ferratas meet (a route is made of trails, so it adds no path)."""
    log("\n== Via ferratas and routes: startsAt / endsAt; geometry of the routes")
    trail_fields, trails = read_csv("trails.csv")
    tp_fields, tps = read_csv("trail_points.csv")
    vf_fields, vfs = read_csv("via_ferratas.csv")
    kx, ky = 111320 * math.cos(math.radians(46.0)), 110574.0
    xy = lambda lat, lon: (lon * kx, lat * ky)
    line = lambda w: [[(float(b), float(a)) for a, b in re.findall(r"(-?\d+\.\d+) (-?\d+\.\d+)", p)]
                      for p in re.findall(r"\(([^()]+)\)", w)]
    tracks = {t["pathId"]: [xy(*p) for p in line(t["geometry"])[0]] for t in trails}
    boxes = {k: (min(x for x, _ in v), max(x for x, _ in v), min(y for _, y in v), max(y for _, y in v)) for k, v in tracks.items()}
    trail_of = {t["pathId"]: t for t in trails}
    paths, ends = defaultdict(set), defaultdict(set)  # trail point -> paths that meet there / start or end there
    for t in trails:
        for c in ("startsAt", "endsAt"):
            paths[t[c]].add(t["pathId"])
            ends[t[c]].add(t["pathId"])
        for p in filter(None, t["passesThrough"].split(";")):
            paths[p].add(t["pathId"])

    def position(code, p):
        """nearest segment of a track and distance along it: the order of a point along the track"""
        pts, best = tracks[code], None
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            d, q = point_seg(p, a, b)
            if best is None or d < best[0]:
                best = (d, i, math.dist(a, q))
        return best

    how, through = Counter(), Counter()

    def trail_point(lat, lon, path, label="via ferrata", meets=True):
        p = xy(lat, lon)
        d, pid = min((math.dist(p, xy(float(r["latitude"]), float(r["longitude"]))), r["placeId"]) for r in tps)
        if d > SNAP_M:
            lat, lon = round(lat, 7), round(lon, 7)
            pid = f"tp:{lat:.5f},{lon:.5f}"
            assert all(r["placeId"] != pid for r in tps), f"trail point id {pid} already used"
            tps.append({"placeId": pid, "name": "", "latitude": lat, "longitude": lon, "elevation": ""})
            for code, (x0, x1, y0, y1) in boxes.items():  # SAT tracks through the new point
                if x0 - SNAP_M <= p[0] <= x1 + SNAP_M and y0 - SNAP_M <= p[1] <= y1 + SNAP_M and position(code, p)[0] <= SNAP_M:
                    t = trail_of[code]
                    on = [*filter(None, t["passesThrough"].split(";")), pid]
                    coords = {r["placeId"]: xy(float(r["latitude"]), float(r["longitude"])) for r in tps if r["placeId"] in on}
                    t["passesThrough"] = ";".join(sorted(on, key=lambda x: position(code, coords[x])[1:]))
                    paths[pid].add(code)
                    through[code] += 1
            how[f"{label}: new trail point"] += 1
        else:
            how[f"{label}: existing trail point"] += 1
        if meets:
            paths[pid].add(path)
        ends[pid].add(path)
        return pid

    shape = Counter()
    for v in vfs:
        if v["pathId"] in trail_of:  # SAT: the same entity as the trail
            v["startsAt"], v["endsAt"] = trail_of[v["pathId"]]["startsAt"], trail_of[v["pathId"]]["endsAt"]
            shape["SAT, from trails.csv"] += 1
            continue
        parts = line(v["geometry"])
        count = Counter((round(q[0], 6), round(q[1], 6)) for part in parts for q in (part[0], part[-1]))
        free = [q for part in parts for q in (part[0], part[-1]) if count[(round(q[0], 6), round(q[1], 6))] % 2]
        free = list(dict.fromkeys(free))  # in geometry order, each once
        if not free:  # a closed loop: it starts and ends at the same point
            free = [parts[0][0]] * 2
        v["startsAt"] = trail_point(*free[0], v["pathId"])
        v["endsAt"] = trail_point(*free[1], v["pathId"]) if len(free) == 2 else ""
        shape["OSM, one line" if len(free) == 2 else f"OSM, {len(free)} free ends: endsAt empty"] += 1
    # an OSM via ferrata that passes within SNAP_M of a trail point also meets the paths there (for kind;
    # the teleology has no passesThrough for via ferratas): for example a variant that starts on it
    for v in vfs:
        if v["pathId"] not in trail_of:
            for part in line(v["geometry"]):
                pts = [xy(*q) for q in part]
                x0, x1 = min(x for x, _ in pts) - SNAP_M, max(x for x, _ in pts) + SNAP_M
                y0, y1 = min(y for _, y in pts) - SNAP_M, max(y for _, y in pts) + SNAP_M
                for r in tps:
                    p = xy(float(r["latitude"]), float(r["longitude"]))
                    if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and \
                            any(point_seg(p, a, b)[0] <= SNAP_M for a, b in zip(pts, pts[1:])):
                        paths[r["placeId"]].add(v["pathId"])

    # routes
    rels = {e["id"]: e for e in osm("osm_route_geometry.json") if e["type"] == "relation"}
    valley, _ = area_index("osm_valley_boundaries.json")

    def main_ways(rel, seen):
        """the ways of a route relation and of its stages (child relations), in member order"""
        seen.add(rel["id"])
        out = []
        for m in rel["members"]:
            if m.get("role", "") in ROUTE_ROLES:
                if m["type"] == "way":
                    out.append([(p["lat"], p["lon"]) for p in m["geometry"]])
                elif m["type"] == "relation" and m["ref"] in rels and m["ref"] not in seen:
                    out += main_ways(rels[m["ref"]], seen)
        return out

    route_fields, routes = read_csv("routes.csv")
    rshape, outside = Counter(), Counter()
    for r in routes:
        ways = main_ways(rels[int(r["osmId"].split("/")[1])], set())
        parts, fresh = [], False  # consecutive ways that touch form one line; fresh: a single way, can be reversed
        for w in ways:
            if parts:
                last = parts[-1]
                if fresh and last[0] in (w[0], w[-1]) and last[-1] not in (w[0], w[-1]):
                    last.reverse()
                if last[-1] in (w[0], w[-1]):
                    last += (w if last[-1] == w[0] else w[::-1])[1:]
                    fresh = False
                    continue
            parts.append(list(w))
            fresh = True
        degree = Counter(q for w in ways for q in (w[0], w[-1]))
        free = list(dict.fromkeys(q for part in parts for q in (part[0], part[-1]) if degree[q] == 1))
        if not free:  # a loop
            free = [parts[0][0]] * 2
        rshape["one line (2 free ends)" if len(free) == 2 else "more than 2 free ends: endsAt empty"] += 1
        r["geometry"] = wkt_line(parts)
        for c, q in (("startsAt", free[0]), ("endsAt", free[1] if len(free) == 2 else None)):
            if q is None:
                r[c] = ""
            elif valley(*q)[1] in ("inside", "border"):
                r[c] = trail_point(*q, r["pathId"], "route", meets=False)
            else:
                r[c] = ""
                outside[c] += 1
        # some relations list their ways from the arrival: when the 'from' tag names the end point, or the
        # 'to' tag the start point (SAT names), and not the other way round, start and end are swapped
        tags = rels[int(r["osmId"].split("/")[1])]["tags"]
        if r["startsAt"] and r["endsAt"] and tags.get("from") and tags.get("to"):
            name = {p["placeId"]: norm_name(p["name"]) for p in tps if p["placeId"] in (r["startsAt"], r["endsAt"])}
            same = lambda tag, pid: bool(name[pid]) and (norm_name(tag) in name[pid] or name[pid] in norm_name(tag))
            if (same(tags["from"], r["endsAt"]) or same(tags["to"], r["startsAt"])) and \
                    not (same(tags["from"], r["startsAt"]) or same(tags["to"], r["endsAt"])):
                r["startsAt"], r["endsAt"] = r["endsAt"], r["startsAt"]
                rshape["start and end swapped (from / to tags)"] += 1

    for r in tps:
        r["kind"] = ";".join(k for k, ok in (("junction", len(paths[r["placeId"]]) >= 2),
                                            ("named point", bool(ends[r["placeId"]]))) if ok)
    log(f"  via ferratas: {dict(shape)}")
    log(f"  routes: {dict(rshape)}; ends outside the province (empty): {dict(outside)}; "
        f"vertices of the route geometries: {sum(len(re.findall(r'-?[0-9.]+ -?[0-9.]+', r['geometry'])) for r in routes)}")
    log(f"  ends: {dict(how)}; SAT trails that now pass through a new trail point: {len(through)} trails, "
        f"{sum(through.values())} links")
    log(f"  trail points: {len(tps)}; kind: {dict(Counter(r['kind'] for r in tps))}")
    write("trail_points.csv", sorted(tps, key=lambda r: r["placeId"]), tp_fields)
    write("trails.csv", trails, trail_fields)
    fields = [f for f in vf_fields if f != "geometry"] + ["startsAt", "endsAt", "geometry"]
    write("via_ferratas.csv", vfs, fields)
    write("routes.csv", routes, [*route_fields, "startsAt", "endsAt", "geometry"])


# ---------------------------------------------------------------- OSM points of interest
KIND = {"MountainHut": "mountain hut", "Bivouac": "bivouac", "Restaurant": "restaurant", "Malga": "malga",
        "Agriturismo": "agriturismo"}
# words for "lake" at the start of a name: Italian, Trentino dialect (laghestel), Ladin (lac, lach, lech,
# lagusel, lagostèl), Mocheno (sea)
LAKE_WORDS = {"lago", "laghetto", "laghetti", "laghi", "laghet", "laghestel", "laghestello", "lac", "lach", "lech",
              "lagusel", "lagostèl", "sea"}


def lake_name(name):
    """A reservoir, a pond or a water body with no water=* tag is a lake if a part of its name ('A - B') starts
    with a word for lake: 'Lago di Stramentizzo', 'Lago di Ledro' (tagged pond in OSM), 'Sea va Hardimbl -
    Lago di Erdemolo'. Unnamed ones and names like 'Bacino ...', 'Vasca ...', 'Acquedotto ...', 'Alveo del
    Lago ...' are not lakes."""
    parts = [p.strip().lower() for p in text(name).split(" - ") if p.strip()]
    return any(re.split(r"[\s'’]+", p)[0] in LAKE_WORDS for p in parts)


# ---------------------------------------------------------------- agriturismi (Open Data Trentino)
# names of the list "Agritur attivi" that are abbreviated or older than the OSM ones
AGRITUR_TOWNS = {
    "ALA/AVIO": "Ala", "CADERZONE": "Caderzone Terme", "CANAL S. BOVO": "Canal San Bovo",
    "FAI D/PAGANELLA": "Fai della Paganella", "POZZA DI FASSA": "San Giovanni di Fassa - Sèn Jan",
    "PREDAIA/SFRUZ": "Predaia", "PRIMIERO S. MARTINO DI CASTROZZA": "Primiero San Martino di Castrozza",
    "RIVA D/GARDA": "Riva del Garda", "RONCEGNO": "Roncegno Terme", "ROVERE' D/LUNA": "Roveré della Luna",
    "S. LORENZO DORSINO": "San Lorenzo Dorsino", "S. ORSOLA TERME": "Sant'Orsola Terme",
    "SAN GIOVANNI DI FASSA – SEN JEAN": "San Giovanni di Fassa - Sèn Jan", "SAN MICHELE A/A": "San Michele all'Adige",
    "SORAGA": "Soraga di Fassa", "TIONE": "Tione di Trento", "TORBOLE": "Nago-Torbole",
    "VIGO DI FASSA": "San Giovanni di Fassa - Sèn Jan"}
# same farm, checked by hand: N_prog -> OSM element. Mondifrà is in another municipality in OSM (an exclave of Tre
# Ville), the other two are written differently (Klophof / Klopfhof, Tingler Hof / Tinglerhof)
SAME_FARM = {"2": "osm:way/162607233", "201": "osm:node/7810372313", "206": "osm:node/497059302"}
# words that do not tell one farm from another
GENERIC = set("A AGRICOLA AGRITUR AGRITURISMO AGRITURISTICO AI AL ALL ALLA ALLE ALPE AZ AZIENDA BAITA BAR BIOAGRITUR DA DAI "
              "DAL DE DEI DEL DELLA DELLE DELLO DI E ED EL I IL L LA LE LO LOCANDA MALGA MASO OSTERIA PIZZERIA RIFUGIO "
              "RISTORANTE S SEMPLICE SOCIETA SUL TRATTORIA".split())


def name_words(s):
    """The words that identify a farm: no accents, no generic words, double letters = single ('Maso Marocc' in
    the list is 'Maso Maròc' in OSM)."""
    return {re.sub(r"(.)\1", r"\1", w) for w in set(re.findall(r"[A-Z0-9]+", norm_name(s))) - GENERIC}


def read_xls(name):
    """First sheet of an Excel 97-2003 file as a list of dicts (first row = field names). The standard library
    has no .xls reader; this one reads text and number cells only and stops on anything else (formulas)."""
    b = (RAW / name).read_bytes()
    size = 1 << struct.unpack_from("<H", b, 30)[0]
    sector = lambda n: b[(n + 1) * size:(n + 2) * size]
    end = 0xFFFFFFFA  # sector numbers from here on are markers (free, end of chain)
    fat = [x for n in struct.unpack_from("<109I", b, 76) if n < end for x in struct.unpack(f"<{size // 4}I", sector(n))]

    def chain(n):
        out = []
        while n < end:
            out.append(sector(n))
            n = fat[n]
        return b"".join(out)
    directory = chain(struct.unpack_from("<I", b, 48)[0])
    entry = next(directory[i:i + 128] for i in range(0, len(directory), 128)
                 if directory[i:].startswith("Workbook".encode("utf-16le")))
    book = chain(struct.unpack_from("<I", entry, 116)[0])
    records, p = [], 0  # (position, type, content)
    while p + 4 <= len(book):
        kind, n = struct.unpack_from("<2H", book, p)
        records.append((p, kind, book[p + 4:p + 4 + n]))
        p += 4 + n

    # shared strings: one SST record (0xFC) and its CONTINUE records (0x3C); a string can be cut between two
    i = next(k for k, r in enumerate(records) if r[1] == 0xFC)
    parts = [records[i][2]]
    while records[i + 1][1] == 0x3C:
        i += 1
        parts.append(records[i][2])
    strings, k, q = [], 0, 8
    for _ in range(struct.unpack_from("<I", parts[0], 4)[0]):
        if q >= len(parts[k]):
            k, q = k + 1, 0
        n, flags = struct.unpack_from("<HB", parts[k], q)
        q += 3
        extra = 0  # bytes of formatting after the text
        if flags & 8:
            extra += 4 * struct.unpack_from("<H", parts[k], q)[0]
            q += 2
        if flags & 4:
            extra += struct.unpack_from("<I", parts[k], q)[0]
            q += 4
        s = ""
        while True:
            width = 1 + (flags & 1)
            m = min(n - len(s), (len(parts[k]) - q) // width)
            s += parts[k][q:q + m * width].decode("utf-16le" if width == 2 else "latin-1")
            q += m * width
            if len(s) == n:
                break
            k, q, flags = k + 1, 1, parts[k + 1][0]
        while extra:
            m = min(extra, len(parts[k]) - q)
            q, extra = q + m, extra - m
            if extra:
                k, q = k + 1, 0
        strings.append(s)

    def rk(v):  # compressed number
        x = struct.unpack("<i", struct.pack("<I", v))[0] >> 2 if v & 2 else struct.unpack("<d", struct.pack("<Q", (v & ~3) << 32))[0]
        return x / 100 if v & 1 else x
    start = next(struct.unpack_from("<I", r[2])[0] for r in records if r[1] == 0x85)  # first sheet
    cells = {}
    for pos, kind, r in records:
        if pos < start:
            continue
        if kind == 0x0A:  # end of the sheet
            break
        assert kind not in (0x06, 0x204, 0x205), f"{name}: cell type {kind:#x} not supported"
        if kind == 0xFD:
            row, col, _, n = struct.unpack("<3HI", r)
            cells[row, col] = strings[n]
        elif kind == 0x203:
            cells[struct.unpack_from("<2H", r)] = struct.unpack_from("<d", r, 6)[0]
        elif kind == 0x27E:
            cells[struct.unpack_from("<2H", r)] = rk(struct.unpack_from("<I", r, 6)[0])
        elif kind == 0xBD:
            row, col = struct.unpack_from("<2H", r)
            for j in range((len(r) - 6) // 6):
                cells[row, col + j] = rk(struct.unpack_from("<I", r, 6 + 6 * j)[0])
    head = {c: text(str(v)) for (r, c), v in cells.items() if r == 0}
    rows = [{h: text(str(cells.get((r, c), ""))) for c, h in head.items()} for r in range(1, max(r for r, _ in cells) + 1)]
    return [r for r in rows if any(r.values())]


def add_agriturismi(food, malghe):
    """The official list of the agriturismi (Open Data Trentino, 2024) is the main source, OSM the fallback
    (Purpose Formalization Sheet). A farm of the list that serves meals to passers-by is a food place:
      - the same farm in OSM (same municipality and same name; or, for an OSM element called Agritur or Malga,
        one name contained in the other apart from the words of the municipality, within 250 m when the list has
        the position) keeps the OSM position,
        name and osmId, gets placeId odt:<N_prog> and the kind `agriturismo` (`malga` too when the list says so).
        The OSM food places come first, then the elements named Malga that OSM does not tag as a food place;
      - a farm not found in OSM is added with the position of the list, if it has one in its municipality.
    An OSM agriturismo that the list gives without meals for passers-by (rooms only) is not a food place.
    The altitude of the list is not used: for some malghe it is the one of the farm in the valley (Malga Mondifrà
    782 m, 1637 m in the SAT catalogue)."""
    locate, areas = area_index("osm_municipality_boundaries.json")
    towns = {norm_name(v): nm for nm, _, _ in areas for v in (nm, *re.split(r"\s+-\s+", nm))}
    farms = [r for r in read_xls("pat_agritur_attivi.xls") if r["pubblicare"] in ("SÌ", "SI")]
    serving = [r for r in farms if r["Servizio_Ristorante_per_passanti"] == "SI"]
    candidates = [(tier, locate(r["latitude"], r["longitude"])[0], name_words(r["name"]), r)
                  for tier, rows in enumerate((food, malghe)) for r in rows]

    def find(farm):
        town = towns[norm_name(AGRITUR_TOWNS.get(farm["Comune_Sede_Agriturismo"], farm["Comune_Sede_Agriturismo"]))]
        lat, lon = number(farm["Latitudine"]), number(farm["Longitudine"])
        here = (lat, lon) if lat and lon and locate(lat, lon)[0] == town else None
        words, found, by_hand = name_words(farm["Denominazione_Agriturismo"]), [], SAME_FARM.get(farm["N_prog"])
        for tier, t, w, r in candidates:
            if by_hand == r["placeId"]:
                return here, r, 0
            if t == town and w and words and r["placeId"].startswith("osm:"):
                d = haversine(here, (r["latitude"], r["longitude"])) if here else 0
                a, b = words - name_words(town), w - name_words(town)
                part = a and b and (a <= b or b <= a) and re.search("agrit|malga", r["name"], re.I) and d <= 250
                if w == words or part:
                    found.append((tier, w != words, d, r, w))
        found.sort(key=lambda x: x[:3])
        best = [x for x in found if x[:2] == found[0][:2]]
        if found and found[0][1] and len({frozenset(x[4]) for x in best}) > 1:  # 'Malga X bassa' or 'alta'?
            return here, None, 0
        return here, (found[0][3] if found else None), (found[0][2] if found else 0)

    how, far, lost, seen = Counter(), [], [], set()
    for farm in serving:
        here, r, d = find(farm)
        kinds = {"agriturismo"} | ({"malga"} if farm["malga"].upper() == "SI" else set())
        place_id = f"odt:{farm['N_prog']}"
        assert place_id not in seen
        seen.add(place_id)
        if r is not None:
            how["in OSM as " + (r.get("kind") or "a Malga that is not a food place")] += 1
            if d > 250:
                far.append(f"{r['name']} ({d:.0f} m)")
            if "kind" not in r:
                kinds.add("malga")
                food.append(r)
            r["kind"] = ";".join(sorted(kinds | set(filter(None, r.get("kind", "").split(";")))))
            r["placeId"] = place_id
        elif here:
            how["only in the list, with its position"] += 1
            food.append({"placeId": place_id, "osmId": "", "name": farm["Denominazione_Agriturismo"], "latitude": here[0],
                         "longitude": here[1], "kind": ";".join(sorted(kinds))})
        else:
            how["not in OSM and without a valid position (left out)"] += 1
            lost.append(farm["Denominazione_Agriturismo"])
    rooms = {id(r): r["name"] for farm in farms if farm not in serving for r in [find(farm)[1]]
             if r is not None and r.get("kind") == "agriturismo"}
    food[:] = [r for r in food if id(r) not in rooms]
    log(f"  agriturismi of the list: {len(farms)} active, {len(serving)} serve meals to passers-by: {dict(how)}")
    log(f"    same farm, but list and OSM positions more than 250 m apart (OSM kept): {far}")
    log(f"    left out, no position: {lost}")
    log(f"    OSM agriturismi without meals for passers-by in the list, filtered out: {len(rooms)} {sorted(rooms.values())}")


def clean_pois():
    log("\n== Points of interest (OSM)")
    merged = {}
    for f in ("osm_restaurants_huts.json", "osm_malghe_agriturismi.json"):
        for e in osm(f):
            merged.setdefault((e["type"], e["id"]), e)
    classes, dropped, other_malghe = defaultdict(list), Counter(), []
    food = {"restaurant", "cafe", "fast_food", "bar", "biergarten"}
    for e in merged.values():
        t = e["tags"]
        is_basic_hut = t.get("amenity") == "shelter" and t.get("shelter_type") == "basic_hut"
        is_agri = t.get("guest_house") == "agritourism" or t.get("agritourism", "no") != "no"
        if re.match(r"(?i)malga\b", t.get("name", "")):
            if t.get("amenity") in food or t.get("tourism") in ("alpine_hut", "wilderness_hut") or t.get("shop") == "farm" or is_basic_hut:
                cls = "Malga"
            else:
                main = next((k for k in ("place", "tourism", "building", "amenity", "landuse") if k in t), "other tags")
                dropped[f"named 'Malga', tagged as {main} (not a food place)"] += 1
                other_malghe.append(place_row(e))
                continue
        elif t.get("tourism") == "alpine_hut":
            cls = "MountainHut"  # huts with amenity=restaurant stay huts (team rule, 20/11)
        elif t.get("tourism") == "wilderness_hut" or is_basic_hut:
            cls = "Bivouac"
        elif is_agri:
            cls = "Agriturismo"
        elif t.get("amenity") == "restaurant":
            cls = "Restaurant"
        elif t.get("shop") == "farm":
            dropped["shop=farm not named 'Malga' (farm shop, not a malga)"] += 1
            continue
        else:
            dropped["other"] += 1
            continue
        kinds = {KIND[cls]}
        if cls in ("Restaurant", "Malga", "Agriturismo"):  # a food place can be of several kinds
            if t.get("amenity") == "restaurant":
                kinds.add("restaurant")
            if re.search("agritur", t.get("name", ""), re.I):
                kinds.add("agriturismo")
        classes[cls].append({**place_row(e), "kind": ";".join(sorted(kinds))})
    log("  kept:", {k: len(v) for k, v in classes.items()})
    log("  filtered out:", dict(dropped))
    # one file per entity type of the teleology, the subtype in `kind`
    write("shelters.csv", classes["MountainHut"] + classes["Bivouac"], PLACE + ["kind"])
    food_places = classes["Restaurant"] + classes["Malga"] + classes["Agriturismo"]
    add_agriturismi(food_places, other_malghe)
    log("  food places, kind:", dict(Counter(r["kind"] for r in food_places).most_common()))
    write("food_places.csv", food_places, PLACE + ["kind"])

    write("landforms.csv", [{**place_row(e), "kind": "peak" if e["tags"].get("natural") == "peak" else "mountain pass"}
                            for e in osm("osm_peaks_passes.json")], PLACE + ["kind"])
    scenic, water = [], Counter()
    for e in osm("osm_lakes_viewpoints.json"):
        t = e["tags"]
        w = t.get("water") or "no water tag"
        lake = w == "lake" or (t.get("natural") == "water" and w in ("reservoir", "pond", "no water tag")
                               and lake_name(t.get("name")))
        if t.get("natural") == "water":
            water[f"{w}: {'lake' if lake else 'not a lake (no name)' if not t.get('name') else 'not a lake (name)'}"] += 1
        kinds = [k for k, ok in (("lake", lake), ("viewpoint", t.get("tourism") == "viewpoint")) if ok]
        if kinds:
            scenic.append({**place_row(e), "kind": ";".join(kinds)})
    log("  water bodies:", dict(sorted(water.items())))
    write("scenic_spots.csv", scenic, PLACE + ["kind"])

    # all parkings are kept (team decision 27/11)
    write("parkings.csv", [place_row(e) for e in osm("osm_parking.json")], PLACE)


# ---------------------------------------------------------------- administrative areas (point in polygon)
BAND = 0.01  # degrees of latitude: the boundary segments are indexed by latitude band


def area_index(name, snap=SNAP_M):
    """OSM boundary relations in raw/<name> -> (locate, areas).

    locate(lat, lon) -> (area name or None, how):
      "inside":  the point is in the area (even-odd ray casting on all the member ways, so inner rings
                 are holes; a bounding box and the latitude band of the point first);
      "border":  outside every area but within snap metres of a boundary (a pass or a peak on the province
                 border): the nearest area;
      "outside": farther than that;
      "several": in two areas (overlapping boundaries), no area given.
    areas: [(name, (minlat, maxlat, minlon, maxlon), latitude band -> segments)]."""
    areas = []
    for e in osm(name):
        bands = defaultdict(list)
        for m in e["members"]:
            if m["type"] == "way":
                for a, b in zip(m["geometry"], m["geometry"][1:]):
                    for k in range(int(min(a["lat"], b["lat"]) // BAND), int(max(a["lat"], b["lat"]) // BAND) + 1):
                        bands[k].append((a["lat"], a["lon"], b["lat"], b["lon"]))
        bx = e["bounds"]
        areas.append((text(e["tags"].get("name")), (bx["minlat"], bx["maxlat"], bx["minlon"], bx["maxlon"]), bands))
    kx, ky = 111320 * math.cos(math.radians(46.0)), 110574.0  # metres per degree around Trentino
    dlat, dlon = snap / ky, snap / kx

    def locate(lat, lon):
        found = []
        for nm, (la0, la1, lo0, lo1), bands in areas:
            if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                n = sum(1 for y1, x1, y2, x2 in bands.get(int(lat // BAND), ())
                        if (y1 > lat) != (y2 > lat) and x1 + (lat - y1) * (x2 - x1) / (y2 - y1) > lon)
                if n % 2:
                    found.append(nm)
        if found:
            return (found[0], "inside") if len(found) == 1 else (None, "several")
        p, best = (lon * kx, lat * ky), (math.inf, None)
        for nm, (la0, la1, lo0, lo1), bands in areas:
            if la0 - dlat <= lat <= la1 + dlat and lo0 - dlon <= lon <= lo1 + dlon:
                for k in range(int((lat - dlat) // BAND), int((lat + dlat) // BAND) + 1):
                    for y1, x1, y2, x2 in bands.get(k, ()):
                        d = point_seg(p, (x1 * kx, y1 * ky), (x2 * kx, y2 * ky))[0]
                        if d < best[0]:
                            best = (d, nm)
        return (best[1], "border") if best[0] <= snap else (None, "outside")
    return locate, areas


# ---------------------------------------------------------------- public transport


def gtfs_bus_stops(feed, in_province):
    z = zipfile.ZipFile(RAW / f"gtfs_{feed}.zip")
    rd = lambda f: csv.DictReader(io.TextIOWrapper(z.open(f), "utf-8-sig"))
    routes = {r["route_id"]: r for r in rd("routes.txt")}
    trip_route = {t["trip_id"]: t["route_id"] for t in rd("trips.txt")}
    served = defaultdict(set)
    for st in rd("stop_times.txt"):
        served[st["stop_id"]].add(trip_route[st["trip_id"]])
    rows, skipped = [], Counter()
    for s in rd("stops.txt"):
        rs = served.get(s["stop_id"], set())
        if not rs:
            skipped["no trip stops here"] += 1
            continue
        if not any(routes[r]["route_type"] == "3" for r in rs):
            skipped["only rail / cable car (taken from OSM)"] += 1
            continue
        if not in_province(float(s["stop_lat"]), float(s["stop_lon"])):
            skipped["outside the Provincia di Trento"] += 1
            continue
        rows.append({"placeId": f"gtfs:{feed}:{s['stop_id']}", "name": text(s["stop_name"]),
                     "latitude": float(s["stop_lat"]), "longitude": float(s["stop_lon"]), "kind": "bus stop"})
    log(f"  GTFS {feed}: {len(rows)} bus stops; skipped {dict(skipped)}")
    return rows


def clean_transport():
    log("\n== Public transport stops (GTFS + OSM) and journeys (cable cars)")
    # the OSM data are limited to the province (the 16 Comunità di Valle), the GTFS feeds are not
    valley, _ = area_index("osm_valley_boundaries.json")
    in_province = lambda lat, lon: valley(lat, lon)[1] in ("inside", "several")
    rows = gtfs_bus_stops("extraurbano", in_province) + gtfs_bus_stops("urbano", in_province)
    els = osm("osm_transport.json")
    for e in els:
        if e["tags"].get("railway") in ("station", "halt"):
            # a funicular is tagged railway=station too, but it is no train: with the cable cars
            funicular = e["tags"].get("station") == "funicular"
            rows.append({**place_row(e), "kind": "cable car station" if funicular else "train station"})
    funiculars = [r["name"] for r in rows if r["kind"] == "cable car station"]
    lines = [e for e in els if e["type"] == "way" and e["tags"].get("aerialway") in ("cable_car", "gondola")]
    stations = [e for e in els if e["tags"].get("aerialway") == "station"]
    # for every end of a cable car / gondola line, the nearest station within 50 m; the others serve ski lifts
    chosen, no_station, ends_of = {}, 0, {}
    for l in lines:
        ends_of[l["id"]] = []
        for p in (l["geometry"][0], l["geometry"][-1]):
            d, s = min(((haversine((p["lat"], p["lon"]), point(s)), s) for s in stations), key=lambda x: x[0])
            if d <= 50:
                chosen[(s["type"], s["id"])] = s
                ends_of[l["id"]].append(f"osm:{s['type']}/{s['id']}")
            else:
                no_station += 1
    rows += [{**place_row(s), "kind": "cable car station"} for s in chosen.values()]
    log(f"  OSM: {sum(1 for r in rows if r['kind'] == 'train station')} train stations; {len(chosen)} cable car stations "
        f"(nearest station within 50 m of each of the {2 * len(lines)} line ends; {no_station} ends without a station); "
        f"{len(stations) - len(chosen)} other aerialway stations (ski lifts) filtered out; {len(funiculars)} funicular stations, "
        f"kind cable car station: {funiculars}")
    write("public_transport_stops.csv", rows, ["placeId", "osmId", "name", "latitude", "longitude", "elevation", "kind"])
    # Public Transport Journeys: a ride from one station of a line to the other, in both directions (a cable
    # car carries people up and down); only the lines with a station at both ends; no change of vehicle
    jr = []
    for l in lines:
        if len(ends_of[l["id"]]) == 2 and ends_of[l["id"]][0] != ends_of[l["id"]][1]:
            a, b = ends_of[l["id"]]
            minutes = aerialway_minutes(l["tags"].get("aerialway:duration"))
            jr += [{"from": x, "to": y, "travelTime": minutes, "transfers": 0} for x, y in ((a, b), (b, a))]
    keys = Counter((r["from"], r["to"]) for r in jr)
    assert max(keys.values()) == 1, f"two lines between the same stations: {[k for k, n in keys.items() if n > 1]}"
    log(f"  cable car journeys: {len(jr)} = 2 directions x {len(jr) // 2} lines with a station at both ends "
        f"(of {len(lines)} lines), with travelTime: {sum(1 for r in jr if r['travelTime'])}; unparsed durations: "
        f"{[l['tags']['aerialway:duration'] for l in lines if l['tags'].get('aerialway:duration') and aerialway_minutes(l['tags']['aerialway:duration']) is None]}")
    write("public_transport_journeys.csv", jr, ["from", "to", "travelTime", "transfers"])


# ---------------------------------------------------------------- weather (snow fields)
def check_utm():
    """The conversion is checked on the Meteotrentino stations, which have both UTM and lat/lon."""
    xml = (RAW / "meteotrentino_stations.xml").read_text(encoding="utf-8")
    err = []
    for a in re.findall(r"<anagrafica>(.*?)</anagrafica>", xml, re.S):
        g = lambda k: float(re.search(f"<{k}>([^<]+)</{k}>", a).group(1))
        lat, lon = utm32_to_wgs84(g("est"), g("north"))
        err.append(haversine((lat, lon), (g("latitudine"), g("longitudine"))))
    log(f"  UTM check on {len(err)} stations: median error {statistics.median(err):.1f} m; "
        f"{sum(e > 100 for e in err)} stations where UTM and lat/lon disagree by more than 100 m in the source itself")
    assert statistics.median(err) < 20, "UTM conversion is wrong"


def clean_snow():
    log("\n== Weather points (snow fields) and snow observations (Meteotrentino)")
    check_utm()
    xml = (RAW / "meteotrentino_snow_fields.xml").read_text(encoding="utf-8")
    points = {}
    for a in re.findall(r"<anagrafica_neve>(.*?)</anagrafica_neve>", xml, re.S):
        g = lambda k: (re.search(f"<{k}>([^<]*)</{k}>", a).group(1)).strip()
        # the labels are swapped in the source: utmlat holds the easting, utmlon the northing
        lat, lon = utm32_to_wgs84(float(g("utmlat")), float(g("utmlon")))
        points[g("codice")] = {"pointId": g("codice"), "latitude": lat, "longitude": lon, "elevation": int(float(g("quota"))),
                               "kind": "snow field", "snowFieldCode": g("codice"), "snowFieldName": text(g("nome"))}
    lats = [p["latitude"] for p in points.values()]
    lons = [p["longitude"] for p in points.values()]
    assert 45.6 < min(lats) and max(lats) < 46.6 and 10.3 < min(lons) and max(lons) < 12.0, "snow fields outside Trentino"
    # the model points: grid of 2.5 km built in Phase 1, which also lists the same 55 snow fields
    grid = json.loads((RAW / "weather_points.json").read_bytes())
    assert {p["pointId"] for p in grid if p["kind"] == "snow field"} == set(points), "snow fields differ from weather_points.json"
    model = [{**p, "elevation": round(p["elevation"])} for p in grid if p["kind"] == "model point"]
    log(f"  weather points: {len(points)} snow fields, {len(model)} model points")
    write("weather_points.csv", sorted([*points.values(), *model], key=lambda p: p["pointId"]),
          ["pointId", "latitude", "longitude", "elevation", "kind", "snowFieldCode", "snowFieldName"])

    raw = (RAW / "meteotrentino_snow_history.csv").read_bytes().decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(raw), delimiter=";"))
    by_day = defaultdict(list)
    not_in_list = Counter()
    for r in rows:
        if r["codice_campo"] not in points:
            not_in_list[r["codice_campo"]] += 1
            continue
        dd, mm, yyyy = r["DataRilievo"][:10].split("/")
        by_day[(r["codice_campo"], f"{yyyy}-{mm}-{dd}T00:00:00")].append(r)  # xsd:dateTime
    obs, dup = [], 0
    for (code, day), rs in sorted(by_day.items()):
        if len(rs) > 1:
            dup += 1
        r = max(rs, key=lambda x: int(x["Ora"] or 0))  # several observations on the same day: keep the latest
        hs = number(r["HSnum"])
        hn = number(r["HNnum"])
        assert hs is not None and 0 <= hs <= 600, f"snow depth out of range: {r}"
        obs.append({"observedAt": code, "date": day, "observationType": "snow depth", "value": round(hs),
                    "unit": "cm", "source": "Meteotrentino"})
        if hn is not None:  # fresh snow not observed ('///' or empty): no observation
            obs.append({"observedAt": code, "date": day, "observationType": "new snow", "value": round(hn),
                        "unit": "cm", "source": "Meteotrentino"})
    log(f"  observations from fields not in the field list (no coordinates), filtered out: {dict(not_in_list)}")
    log(f"  field-days with more than one observation: {dup} (latest of the day kept)")
    types = Counter(o["observationType"] for o in obs)
    log(f"  observations: {dict(types)}; field-days without new snow ('///' or empty in HN, no row): "
        f"{types['snow depth'] - types['new snow']}")
    write("weather_observations_snow.csv", obs, OBS)


# Open-Meteo variable -> (unit expected in the file, observationType, unit written, factor, output file)
OPEN_METEO = {
    "precipitation_sum": ("mm", "precipitation", "mm", 1, "precipitation"),
    "rain_sum": ("mm", "rain", "mm", 1, "rain"),
    "snowfall_sum": ("cm", "snowfall", "cm", 1, "snowfall"),
    "snow_depth_max": ("m", "snow depth", "cm", 100, "snow_depth"),
    "cloud_cover_mean": ("%", "cloud cover", "%", 1, "cloud_cover"),
    "wind_gusts_10m_max": ("km/h", "maximum wind gust", "km/h", 1, "wind_gust"),
    "weather_code": ("wmo code", "weather code", "WMO code", 1, "weather_code")}


def clean_openmeteo():
    """Open-Meteo daily values -> one row per point, day and variable (only the variables used by the CQs), one
    file per variable: all together they would pass the 100 MB that GitHub accepts for a file."""
    log("\n== Weather observations at the weather points (Open-Meteo)")
    points = {r["pointId"] for r in read_csv("weather_points.csv")[1]}
    # point + date + type is the key of an observation: where Meteotrentino measured the snow depth of a snow
    # field on that day, the measure stays and the model value is left out
    measured = {(r["observedAt"], r["date"], r["observationType"]) for r in read_csv("weather_observations_snow.csv")[1]}
    archive, codes = (json.loads((RAW / f).read_bytes()) for f in ("openmeteo_weather_points.json", "openmeteo_weather_codes.json"))
    assert {p["point_id"] for p in archive} == points and {p["point_id"] for p in codes} <= points, "weather points differ"
    for k, (unit_in, obs_type, unit_out, factor, name) in OPEN_METEO.items():
        rows, skipped, values = [], 0, []
        for p in codes if k == "weather_code" else archive:
            assert p["daily_units"][k] == unit_in, f"{k} is in {p['daily_units'][k]}, expected {unit_in}"
            assert len(p["daily"]["time"]) == len(p["daily"][k])
            for day, v in zip(p["daily"]["time"], p["daily"][k]):
                key = (p["point_id"], f"{day}T00:00:00", obs_type)
                if v is None or key in measured:
                    skipped += 1
                    continue
                values.append(round(v * factor, 2))
                rows.append(dict(zip(OBS, (*key, f"{values[-1]:g}", unit_out, "Open-Meteo"))))
        log(f"  {obs_type}: {min(values):g} to {max(values):g} {unit_out}"
            + (f"; {skipped} point-days left out (measured by Meteotrentino)" if skipped else ""))
        write(f"weather_observations_{name}.csv", rows, OBS)


# ---------------------------------------------------------------- car journeys
MAX_SNAP_M = 500  # a parking farther than this from a road open to cars: its driving time is not kept


def clean_car_journeys():
    """Car Journeys (CQ9): from the centre of a municipality to a parking near a via ferrata, driving time
    from OSRM in seconds -> travelTime in minutes."""
    log("\n== Car journeys (OSRM, osrm_car_journeys.json): municipality -> parking near a via ferrata")
    d = json.loads((RAW / "osrm_car_journeys.json").read_bytes())
    assert d["units"] == {"durations": "s", "distances": "m", "snapDistance": "m"}, d["units"]
    far = [p for p in d["destinations"] if p["snapDistance"] > MAX_SNAP_M]
    rows, speeds, shorter = [], [], 0
    for i, o in enumerate(d["origins"]):
        for j, p in enumerate(d["destinations"]):
            sec, metres = d["durations"][i][j], d["distances"][i][j]
            if sec is None or p["snapDistance"] > MAX_SNAP_M:
                continue
            # unit check: road distance (m) / driving time (s) is a driving speed; a road cannot be much
            # shorter than the straight line between the two points
            if metres > 2000:
                speeds.append(metres / sec * 3.6)
            shorter += metres < 0.9 * haversine((o["lat"], o["lon"]), (p["lat"], p["lon"])) - o["snapDistance"] - p["snapDistance"]
            rows.append({"from": text(o["name"]), "to": f"osm:{p['osmId']}", "travelTime": round(sec / 60, 1)})
    med = statistics.median(speeds)
    log(f"  {len(d['origins'])} municipalities x {len(d['destinations'])} parkings within {d['radius_m']} m of a via ferrata; "
        f"parkings farther than {MAX_SNAP_M} m from a road open to cars, not kept: {len(far)} {[p['osmId'] for p in far]}")
    log(f"  unit check, road distance / driving time: median {med:.0f} km/h (journeys over 2 km); "
        f"road shorter than the straight line: {shorter}")
    assert 30 <= med <= 90 and shorter == 0, "OSRM durations or distances are not in s and m"
    write("car_journeys.csv", rows, ["from", "to", "travelTime"])


# ---------------------------------------------------------------- spatial joins
PLACE_FILES = ["trail_points.csv", "landforms.csv", "scenic_spots.csv", "shelters.csv", "food_places.csv",
               "parkings.csv", "public_transport_stops.csv"]  # the entity types with locatedIn
SAMPLE_STEP = 0.003  # degrees (about 300 m): grid of points inside each municipality


def add_column(name, column, value):
    """Rewrite cleaned/<name> with one more column, value(row) for every row."""
    with open(OUT / name, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    for r in rows:
        r[column] = value(r)
    write(name, rows, [*fields, column])


def spatial_joins():
    """isInValley of the municipalities and of the weather points, locatedIn of the places: point in
    polygon on the OSM boundaries of the 16 Comunità di Valle and of the 166 municipalities."""
    log("\n== Spatial joins on the OSM boundaries: isInValley, locatedIn")
    municipality, municipality_areas = area_index("osm_municipality_boundaries.json")
    valley, _ = area_index("osm_valley_boundaries.json")

    # municipality -> valley: the valley of a grid of points inside the municipality (the teleology
    # wants exactly one valley per municipality: the script stops if the points do not agree)
    valley_of, checks = {}, []
    for nm, (la0, la1, lo0, lo1), _ in municipality_areas:
        votes = Counter()
        for i in range(int((la1 - la0) / SAMPLE_STEP) + 1):
            for j in range(int((lo1 - lo0) / SAMPLE_STEP) + 1):
                lat, lon = la0 + (i + 0.5) * SAMPLE_STEP, lo0 + (j + 0.5) * SAMPLE_STEP
                if municipality(lat, lon) == (nm, "inside"):
                    votes[valley(lat, lon)[0]] += 1
        assert votes, f"no grid point inside {nm}"
        top, n = max(((v, c) for v, c in votes.items() if v), key=lambda x: x[1])
        valley_of[nm] = top
        checks.append((n / sum(votes.values()), sum(votes.values()), nm))
    low = min(checks)
    assert low[0] >= 0.99, f"{low[2]}: only {low[0]:.1%} of its points are in {valley_of[low[2]]}"
    log(f"  municipalities -> valley: {len(valley_of)}, grid points every {SAMPLE_STEP}° "
        f"({sum(c[1] for c in checks)} in all, at least {min(checks, key=lambda c: c[1])[1]} per municipality, "
        f"{min(checks, key=lambda c: c[1])[2]}); points in the same valley: lowest share {low[0]:.1%} ({low[2]})")
    log(f"  municipalities per valley: {dict(Counter(valley_of.values()).most_common())}")
    add_column("municipalities.csv", "isInValley", lambda r: valley_of[r["name"]])

    def join(name, column, locate, label):
        how, notes = Counter(), []

        def value(r):
            area, h = locate(float(r["latitude"]), float(r["longitude"]))
            how[h] += 1
            if h != "inside":
                notes.append(f"{r.get(label) or r['placeId']} ({h})")
            return area
        add_column(name, column, value)
        log(f"    {column}: {dict(how)}" + (f"; not inside: {notes}" if notes and len(notes) <= 15 else ""))

    # two snow fields of Meteotrentino (Pampeago - Monsorno, Passo Valles) are 17 and 36 m outside the border
    join("weather_points.csv", "isInValley", area_index("osm_valley_boundaries.json", snap=50)[0], "snowFieldName")
    for f in PLACE_FILES:
        join(f, "locatedIn", municipality, "name")


def main():
    municipality_by_key = clean_areas()
    rels, trail_rels, trail_max_alt = clean_trails(municipality_by_key)
    clean_routes(rels, trail_rels, trail_max_alt)
    clean_via_ferratas()
    path_ends()
    clean_pois()
    clean_transport()
    clean_snow()
    clean_openmeteo()
    clean_car_journeys()
    spatial_joins()
    (OUT / "cleaning_report.txt").write_text("\n".join(REPORT) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
