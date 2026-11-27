"""Phase 2 – Language Definition, data layer: data cleaning and dataset filtering.

Reads the raw files of Phase 1 (information_gathering/raw/) and writes one CSV per entity type in
cleaned/, with the columns named after the terms of the Purpose Formalization Sheet (to be renamed
if the Language Resource Table changes them). For every source it:
  - renames the fields to the language terms,
  - standardises datatypes and units (see UNITS below),
  - handles missing values (empty cell = unknown),
  - filters out the elements and fields that no concept covers.
Linking entities to each other (spatial joins, weather point of a trail, journeys, ...) is NOT done
here: that is Entity Definition (Phase 4).

Run:  python3 clean_data.py        (Python >= 3.9, standard library only)
"""
import csv
import html
import io
import json
import math
import re
import statistics
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE.parent.parent / "Phase 1 - Purpose Definition" / "information_gathering" / "raw"
OUT = HERE / "cleaned"
REPORT = []

# Units of every cleaned column (also in README.md). Lengths in metres, altitudes in metres,
# durations in minutes, snow in centimetres, precipitation in millimetres, wind in km/h.
UNITS = {"length": "m", "minAltitude": "m", "maxAltitude": "m", "elevation": "m", "osmAscent": "m",
         "elevationGain": "m", "durationOutbound": "min", "durationReturn": "min", "totalDuration": "min",
         "travelTime": "min", "snowDepth": "cm", "newSnow": "cm", "snowfall": "cm", "precipitation": "mm",
         "rain": "mm", "cloudCover": "%", "windGustMax": "km/h"}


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
    ele = number(t.get("ele"))
    return {"placeId": f"osm:{e['type']}/{e['id']}", "osmId": f"{e['type']}/{e['id']}", "name": text(t.get("name")),
            "latitude": lat, "longitude": lon, "elevation": round(ele) if ele is not None else None}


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
        rows.append({"name": text(t.get("name")), "istatCode": t.get("ref:ISTAT", ""), "osmId": f"relation/{e['id']}",
                     "latitude": round(centre[0], 7), "longitude": round(centre[1], 7), "centreFrom": how})
        # bilingual names ('Lusérn - Luserna', 'Fierozzo - Vlarotz'): every part is a key, and name:it too
        for variant in (t.get("name"), t.get("name:it"), *re.split(r"\s+-\s+", t.get("name", ""))):
            if variant:
                by_key.setdefault(norm_name(variant), text(t.get("name")))
    log("  centre taken from:", dict(Counter(r["centreFrom"] for r in rows)))
    write("municipalities.csv", sorted(rows, key=lambda r: r["name"]),
          ["name", "istatCode", "osmId", "latitude", "longitude"])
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

    trails, points, names_at = [], {}, defaultdict(Counter)
    unmatched_mun, merged_used, ascent_conflicts, ret_missing = Counter(), Counter(), [], []
    ratio_len, ratio_asc = [], []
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
            pid = f"tp:{lat:.5f},{lon:.5f}"  # same position (within ~1 m) = same trail point
            points.setdefault(pid, {"placeId": pid, "latitude": round(lat, 7), "longitude": round(lon, 7), "elevations": []})
            points[pid]["elevations"].append(int(ele))
            if text(name):
                names_at[pid][text(name)] += 1
            ends.append(pid)
        if hhmm_to_min(d["t_ritorno"]) is None:
            ret_missing.append(code)
        trails.append({
            "satCode": code, "osmId": ";".join(f"relation/{r['id']}" for r in matches), "name": text(d["denominaz"]),
            "difficulty": d["difficolta"], "durationOutbound": hhmm_to_min(d["t_andata"]),
            "durationReturn": hhmm_to_min(d["t_ritorno"]), "length": length,
            "osmAscent": next(iter(ascents)) if len(ascents) == 1 else None,
            "minAltitude": int(d["quota_min"]), "maxAltitude": int(d["quota_max"]),
            "mountainGroup": text(d["gr_mont"]), "crosses": ";".join(crosses),
            "startsAt": ends[0], "endsAt": ends[1], "geometry": wkt_line([d["points"]])})

    med = statistics.median(ratio_len)
    within = sum(0.7 <= x <= 1.4 for x in ratio_len) / len(ratio_len)
    log(f"  unit check, OSM distance (km→m) / SAT length (m): median {med:.3f}, {within:.0%} of {len(ratio_len)} pairs within 0.7–1.4")
    assert 0.9 <= med <= 1.1, "OSM distance and SAT length disagree: unit error?"
    ok_asc = sum(a >= 0.8 * span for a, span in ratio_asc) / len(ratio_asc)
    log(f"  unit check, OSM ascent (m) >= 0.8 × (maxAltitude − minAltitude): {ok_asc:.0%} of {len(ratio_asc)} trails")
    log(f"  trails with an OSM relation: {sum(1 for t in trails if t['osmId'])} of {len(trails)}; "
        f"with osmAscent: {sum(1 for t in trails if t['osmAscent'] is not None)}; ascent conflicts left empty: {ascent_conflicts}")
    log(f"  durationReturn missing ('00:00' in SAT): {ret_missing}")
    log(f"  empty name: {sum(1 for t in trails if not t['name'])}")
    log(f"  municipality names not found in OSM (kept as written): {dict(unmatched_mun) or 'none'}")
    log(f"  old names of merged municipalities replaced: {dict(merged_used) or 'none'} -> {MERGED}")
    write("trails.csv", trails, ["satCode", "osmId", "name", "difficulty", "durationOutbound", "durationReturn",
                                 "length", "osmAscent", "minAltitude", "maxAltitude", "mountainGroup", "crosses",
                                 "startsAt", "endsAt", "geometry"])
    tp = []
    conflicts = 0
    for pid, p in points.items():
        names = names_at[pid].most_common()
        conflicts += len(names) > 1
        p["name"] = names[0][0] if names else ""
        p["elevation"] = round(statistics.median(p.pop("elevations")))
        tp.append(p)
    log(f"  trail points: {len(tp)} (start/end of {len(trails)} trails); points with different names in different trails: {conflicts} (most frequent name kept)")
    write("trail_points.csv", sorted(tp, key=lambda r: r["placeId"]), ["placeId", "name", "latitude", "longitude", "elevation"])
    groups = sorted({t["mountainGroup"] for t in trails if t["mountainGroup"]})
    write("mountain_groups.csv", [{"name": g} for g in groups], ["name"])
    return rels, {t["satCode"] for t in trails}


# ---------------------------------------------------------------- OSM routes
def clean_routes(rels, sat_codes):
    log("\n== Routes (OSM route=hiking, network rwn/nwn/iwn)")
    ids = {r["id"] for r in rels}
    rows, dropped = [], Counter()
    for r in rels:
        t = r["tags"]
        net = t.get("network")
        if net not in ("rwn", "nwn", "iwn"):
            dropped["trail-level relation matched to SAT" if t.get("reg_ref", "").strip().upper() in sat_codes
                    else f"network={net}, not matched to a SAT trail"] += 1
            continue
        members = [m for m in r.get("members", []) if m["type"] == "relation" and m["ref"] in ids]
        length = km_to_m(t.get("distance"))
        rows.append({"osmId": f"relation/{r['id']}", "name": text(t.get("name")), "ref": text(t.get("ref")),
                     "network": net, "length": length, "totalDuration": hhmm_to_min(t.get("duration")),
                     "elevationGain": round(number(t["ascent"])) if number(t.get("ascent")) is not None else None,
                     "composedOf": ";".join(f"relation/{m['ref']}" for m in members),
                     "memberWays": sum(1 for m in r.get("members", []) if m["type"] == "way")})
    log("  relations not kept as Route:", dict(dropped))
    long = [(r["name"], r["length"]) for r in rows if r["length"] and r["length"] > 300000]
    log(f"  routes with length > 300 km (OSM 'distance' of the whole long-distance path, kept): {long}")
    log(f"  with length: {sum(1 for r in rows if r['length'])}, totalDuration: {sum(1 for r in rows if r['totalDuration'])}, "
        f"elevationGain: {sum(1 for r in rows if r['elevationGain'] is not None)}, with member relations: {sum(1 for r in rows if r['composedOf'])}")
    write("routes.csv", rows, ["osmId", "name", "ref", "network", "length", "totalDuration", "elevationGain",
                               "composedOf", "memberWays"])


# ---------------------------------------------------------------- via ferratas
# OSM via_ferrata_scale -> SAT grade. The OSM wiki (Key:via_ferrata_scale) gives the Italian grades
# 0 F, 1 PD, 2 PD, 3 D, 4 TD, 5 ED, 6 ED; SAT has F / PD / D / MD, so TD and ED become MD (its top grade).
SAT_GRADE = {"0": "EEA-F", "1": "EEA-PD", "2": "EEA-PD", "3": "EEA-D", "4": "EEA-MD", "5": "EEA-MD", "6": "EEA-MD"}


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
    out = [{"viaFerrataId": f"sat:{d['numero']}", "satCode": d["numero"], "osmId": ";".join(matched[d["numero"]]),
            "name": text(d["denominaz"]), "difficulty": d["difficolta"], "length": int(d["lun_planim"]),
            "minAltitude": int(d["quota_min"]), "maxAltitude": int(d["quota_max"]), "mountainGroup": text(d["gr_mont"]),
            "durationOutbound": hhmm_to_min(d["t_andata"]), "source": "SAT", "geometry": wkt_line([d["points"]])}
           for d in sat]
    for r in only_osm:
        out.append({**r, "viaFerrataId": f"osm:{r['osmId']}", "difficulty": SAT_GRADE.get(r["viaFerrataScale"][:1], ""),
                    "source": "OSM"})
    log(f"  SAT: {len(sat)} EEA segments, {sum(1 for d in sat if matched[d['numero']])} with an OSM via ferrata within 100 m")
    log(f"  OSM via ferratas already in SAT (filtered out, id kept in osmId of the SAT row): {len(rows) - len(only_osm)}; "
        f"only in OSM (added): {len(only_osm)}, of which named {sum(1 for r in only_osm if r['name'])}, "
        f"with a scale converted to the SAT grade {sum(1 for r in out if r['source'] == 'OSM' and r['difficulty'])}")
    lengths = [r["length"] for r in out]
    log(f"  via ferratas: {len(out)}; length min/median/max: {min(lengths)}/{round(statistics.median(lengths))}/{max(lengths)} m")
    write("via_ferratas.csv", out, ["viaFerrataId", "satCode", "osmId", "name", "difficulty", "viaFerrataScale", "length",
                                    "minAltitude", "maxAltitude", "mountainGroup", "durationOutbound", "source", "geometry"])


# ---------------------------------------------------------------- OSM points of interest
def clean_pois():
    log("\n== Points of interest (OSM)")
    merged = {}
    for f in ("osm_restaurants_huts.json", "osm_malghe_agriturismi.json"):
        for e in osm(f):
            merged.setdefault((e["type"], e["id"]), e)
    classes, dropped = defaultdict(list), Counter()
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
        row = place_row(e)
        row["openingHours"] = text(t.get("opening_hours"))
        row["capacity"] = int(t["capacity"]) if t.get("capacity", "").isdigit() else None
        row["isFreeAccess"] = {"no": True, "yes": False}.get(t.get("fee", ""))
        row["cuisine"] = text(t.get("cuisine")).replace(";", ", ")
        row["servesFood"] = True if (t.get("amenity") in food or t.get("food") == "yes") else (False if cls == "Bivouac" else None)
        classes[cls].append(row)
    log("  kept:", {k: len(v) for k, v in classes.items()})
    log("  filtered out:", dict(dropped))
    write("mountain_huts.csv", classes["MountainHut"], PLACE + ["openingHours"])
    write("bivouacs.csv", classes["Bivouac"], PLACE + ["capacity", "isFreeAccess"])
    write("restaurants.csv", classes["Restaurant"], PLACE + ["cuisine", "servesFood", "openingHours"])
    write("malghe.csv", classes["Malga"], PLACE + ["servesFood", "openingHours"])
    write("agriturismi.csv", classes["Agriturismo"], PLACE + ["servesFood", "openingHours"])

    pp = osm("osm_peaks_passes.json")
    write("peaks.csv", [place_row(e) for e in pp if e["tags"].get("natural") == "peak"], PLACE)
    write("mountain_passes.csv", [place_row(e) for e in pp if e["tags"].get("natural") != "peak"], PLACE)
    lv = osm("osm_lakes_viewpoints.json")
    write("lakes.csv", [place_row(e) for e in lv if e["tags"].get("water") == "lake"], PLACE)
    write("viewpoints.csv", [place_row(e) for e in lv if e["tags"].get("tourism") == "viewpoint"], PLACE)

    # all parkings are kept (team decision 27/11); access says which ones are private or for customers
    parking = []
    for e in osm("osm_parking.json"):
        t = e["tags"]
        row = place_row(e)
        row["capacity"] = int(t["capacity"]) if t.get("capacity", "").isdigit() else None
        row["fee"] = {"yes": True, "no": False}.get(t.get("fee", ""))
        row["access"] = t.get("access", "")
        parking.append(row)
    log("  parking access:", dict(Counter(r["access"] or "(not set)" for r in parking).most_common()))
    write("parkings.csv", parking, PLACE + ["capacity", "fee", "access"])


# ---------------------------------------------------------------- public transport
def province_test():
    """Point-in-polygon on the 16 Comunità di Valle, which together are the Provincia di Trento
    (even-odd ray casting on all the boundary segments, with a bounding box first)."""
    valleys = []
    for e in osm("osm_valley_boundaries.json"):
        segs = [((a["lat"], a["lon"]), (b["lat"], b["lon"])) for m in e["members"] if m["type"] == "way"
                for a, b in zip(m["geometry"], m["geometry"][1:])]
        b = e["bounds"]
        valleys.append(((b["minlat"], b["maxlat"], b["minlon"], b["maxlon"]), segs))

    def inside(lat, lon):
        for (la0, la1, lo0, lo1), segs in valleys:
            if la0 <= lat <= la1 and lo0 <= lon <= lo1:
                n = sum(1 for (y1, x1), (y2, x2) in segs
                        if (y1 > lat) != (y2 > lat) and x1 + (lat - y1) * (x2 - x1) / (y2 - y1) > lon)
                if n % 2:
                    return True
        return False
    return inside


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
        rows.append({"placeId": f"gtfs:{feed}:{s['stop_id']}", "stopId": s["stop_id"], "name": text(s["stop_name"]),
                     "latitude": float(s["stop_lat"]), "longitude": float(s["stop_lon"]), "stopType": "bus stop",
                     "operator": "Trentino Trasporti",
                     "lines": ";".join(sorted({routes[r]["route_short_name"] for r in rs if routes[r]["route_type"] == "3"}))})
    log(f"  GTFS {feed}: {len(rows)} bus stops; skipped {dict(skipped)}")
    return rows


def clean_transport():
    log("\n== Public transport stops (GTFS + OSM) and cable car journeys")
    in_province = province_test()  # the OSM data are limited to the province, the GTFS feeds are not
    rows = gtfs_bus_stops("extraurbano", in_province) + gtfs_bus_stops("urbano", in_province)
    els = osm("osm_transport.json")
    for e in els:
        if e["tags"].get("railway") in ("station", "halt"):
            r = place_row(e)
            r.update(stopType="train station", operator=text(e["tags"].get("operator")))
            rows.append(r)
    lines = [e for e in els if e["type"] == "way" and e["tags"].get("aerialway") in ("cable_car", "gondola")]
    stations = [e for e in els if e["tags"].get("aerialway") == "station"]
    # for every end of a cable car / gondola line, the nearest station within 50 m; the others serve ski lifts
    chosen, no_station = {}, 0
    for l in lines:
        for p in (l["geometry"][0], l["geometry"][-1]):
            d, s = min(((haversine((p["lat"], p["lon"]), point(s)), s) for s in stations), key=lambda x: x[0])
            if d <= 50:
                chosen[(s["type"], s["id"])] = s
            else:
                no_station += 1
    for s in chosen.values():
        r = place_row(s)
        r.update(stopType="cable car station", operator=text(s["tags"].get("operator")),
                 openingPeriod=text(s["tags"].get("opening_hours")))
        rows.append(r)
    log(f"  OSM: {sum(1 for r in rows if r['stopType'] == 'train station')} train stations; {len(chosen)} cable car stations "
        f"(nearest station within 50 m of each of the {2 * len(lines)} line ends; {no_station} ends without a station); "
        f"{len(stations) - len(chosen)} other aerialway stations (ski lifts) filtered out")
    write("public_transport_stops.csv", rows, ["placeId", "stopId", "osmId", "name", "latitude", "longitude", "elevation",
                                               "stopType", "operator", "lines", "openingPeriod"])
    jr = []
    for l in lines:
        a, b = l["geometry"][0], l["geometry"][-1]
        jr.append({"osmId": f"way/{l['id']}", "name": text(l["tags"].get("name")), "aerialwayType": l["tags"]["aerialway"],
                   "travelTime": aerialway_minutes(l["tags"].get("aerialway:duration")),
                   "length": round(line_length([(p["lat"], p["lon"]) for p in l["geometry"]])),
                   "fromLatitude": a["lat"], "fromLongitude": a["lon"], "toLatitude": b["lat"], "toLongitude": b["lon"],
                   "openingPeriod": text(l["tags"].get("opening_hours"))})
    log(f"  cable car journeys: {len(jr)}, with travelTime: {sum(1 for r in jr if r['travelTime'])}; "
        f"unparsed durations: {[l['tags']['aerialway:duration'] for l in lines if l['tags'].get('aerialway:duration') and aerialway_minutes(l['tags']['aerialway:duration']) is None]}")
    write("cable_car_journeys.csv", jr, ["osmId", "name", "aerialwayType", "travelTime", "length", "fromLatitude",
                                         "fromLongitude", "toLatitude", "toLongitude", "openingPeriod"])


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
    write("weather_points.csv", sorted(points.values(), key=lambda p: p["pointId"]),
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
        by_day[(r["codice_campo"], f"{yyyy}-{mm}-{dd}")].append(r)
    obs, dup = [], 0
    for (code, day), rs in sorted(by_day.items()):
        if len(rs) > 1:
            dup += 1
        r = max(rs, key=lambda x: int(x["Ora"] or 0))  # several observations on the same day: keep the latest
        hs = number(r["HSnum"])
        hn = number(r["HNnum"])
        assert hs is not None and 0 <= hs <= 600, f"snow depth out of range: {r}"
        obs.append({"pointId": code, "date": day, "source": "Meteotrentino", "snowDepth": round(hs),
                    "newSnow": round(hn) if hn is not None else None})
    log(f"  observations from fields not in the field list (no coordinates), filtered out: {dict(not_in_list)}")
    log(f"  field-days with more than one observation: {dup} (latest of the day kept)")
    log(f"  newSnow missing ('///' or empty in HN): {sum(1 for o in obs if o['newSnow'] is None)} of {len(obs)}")
    write("weather_observations_snow.csv", obs, ["pointId", "date", "source", "snowDepth", "newSnow"])


def clean_openmeteo(path, id_field, out_name):
    """Open-Meteo daily values -> one row per point and day (columns needed by the CQs only).
    Not run yet: it waits for the Weather Points (see README)."""
    expected = {"precipitation_sum": "mm", "rain_sum": "mm", "snowfall_sum": "cm", "snow_depth_max": "m",
                "weather_code": "wmo code", "cloud_cover_mean": "%", "wind_gusts_10m_max": "km/h"}
    rows = []
    for p in json.loads(Path(path).read_bytes()):
        u, d = p["daily_units"], p["daily"]
        for k, unit in expected.items():
            assert u[k] == unit, f"{k} is in {u[k]}, expected {unit}"
        for i, day in enumerate(d["time"]):
            sd = d["snow_depth_max"][i]
            rows.append({"pointId": p[id_field], "date": day, "source": "Open-Meteo",
                         "precipitation": d["precipitation_sum"][i], "rain": d["rain_sum"][i],
                         "snowfall": d["snowfall_sum"][i],
                         "snowDepth": round(sd * 100) if sd is not None else None,  # m -> cm
                         "weatherCode": d["weather_code"][i], "cloudCover": d["cloud_cover_mean"][i],
                         "windGustMax": d["wind_gusts_10m_max"][i]})
    write(out_name, rows, ["pointId", "date", "source", "precipitation", "rain", "snowfall", "snowDepth",
                           "weatherCode", "cloudCover", "windGustMax"])


def main():
    municipality_by_key = clean_areas()
    rels, sat_codes = clean_trails(municipality_by_key)
    clean_routes(rels, sat_codes)
    clean_via_ferratas()
    clean_pois()
    clean_transport()
    clean_snow()
    (OUT / "cleaning_report.txt").write_text("\n".join(REPORT) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
