"""Phase 1 – Information Gathering: download the data-layer resources, unchanged.

Every file is saved in raw/ exactly as the source returns it (no renaming, no cleaning,
no filtering: that is Language Definition, Phase 2). A file that already exists is
skipped, so delete it to download it again. The window for weather and snow is WINDOW.

The weather is attached to Weather Points (decision of 22/11): weather_points.json is built here
(a regular grid over the province + the Meteotrentino snow fields) and Open-Meteo is downloaded at
those points. That download takes about three days on the free tier: progress is saved after every
batch in raw/openmeteo_weather_points.json.partial, so just run the script again the next day.
The weather code alone comes from the Historical Forecast API (raw/openmeteo_weather_codes.json), only for
the Weather Points near a via ferrata: the archive (reanalysis) never returns thunderstorm codes (95-99),
which CQ8 needs (decision of 02/12). It runs after the archive download and takes less than a day.

Car Journeys (CQ9) come from the public OSRM server: driving time and distance from every municipality to
the parkings near a via ferrata (raw/osrm_car_journeys.json, about 60 requests, a few minutes).

Run:  python3 download_data.py        (Python >= 3.9, standard library only)
      python3 download_data.py --summary   (only print what is in raw/)
"""
import http.client
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"
UA = {"User-Agent": "KG-2026-UniTn-student-project"}
WINDOW = ("2025-10-01", "2026-09-30")  # one year of weather and snow

OVERPASS_MIRRORS = ["https://overpass-api.de/api/interpreter",
                    "https://overpass.kumi.systems/api/interpreter",
                    "https://overpass.private.coffee/api/interpreter"]
T = '[out:json][timeout:300];area["ref:ISTAT"="022"]["admin_level"="6"]->.t;'  # Provincia di Trento
OVERPASS = {
    # "out center" keeps the relation members, needed to know which trails a route is made of
    "osm_hiking_routes.json": T + 'rel(area.t)["route"="hiking"];out center;',
    # the shape of the routes (network rwn/nwn/iwn) and of their stages (child relations): geometry, start,
    # end of a Route; a separate file, because with the geometry of all the 1658 relations it would be huge
    "osm_route_geometry.json": T + 'rel(area.t)["route"="hiking"]["network"~"^(rwn|nwn|iwn)$"]->.r;'
                                   '(.r;rel(r.r););out geom;',
    "osm_restaurants_huts.json": T + '(nwr(area.t)["amenity"="restaurant"];'
                                     'nwr(area.t)["tourism"~"^(alpine_hut|wilderness_hut)$"];'
                                     'nwr(area.t)["amenity"="shelter"]["shelter_type"="basic_hut"];);out tags center;',
    "osm_malghe_agriturismi.json": T + '(nwr(area.t)["name"~"^Malga ",i];nwr(area.t)["shop"="farm"];'
                                       'nwr(area.t)["tourism"="guest_house"]["guest_house"="agritourism"];'
                                       'nwr(area.t)["agritourism"];);out tags center;',
    "osm_peaks_passes.json": T + '(node(area.t)["natural"~"^(peak|saddle)$"];'
                                 'node(area.t)["mountain_pass"="yes"];);out;',
    "osm_via_ferrata.json": T + '(way(area.t)["highway"="via_ferrata"];'
                                'rel(area.t)["route"~"^(ferrata|via_ferrata)$"];);out geom;',
    # water bodies tagged lake, reservoir or pond, and those with no water=* tag (854 on 02/12, among them
    # many named lakes, but also fountains and basins; Lago di Ledro is tagged pond): Phase 2 decides which
    # are lakes
    "osm_lakes_viewpoints.json": T + '(nwr(area.t)["natural"="water"]["water"~"^(lake|reservoir|pond)$"];'
                                     'nwr(area.t)["natural"="water"][!"water"];'
                                     'nwr(area.t)["tourism"="viewpoint"];);out tags center;',
    "osm_parking.json": T + 'nwr(area.t)["amenity"="parking"];out tags center;',
    "osm_transport.json": T + '(nwr(area.t)["railway"~"^(station|halt)$"];'
                              'nwr(area.t)["aerialway"="station"];);out tags center;'
                              'way(area.t)["aerialway"~"^(cable_car|gondola|mixed_lift|chair_lift)$"];out geom;',
    # boundaries with geometry: municipalities (admin_level 8) and Comunità di Valle (admin_level 7)
    "osm_municipality_boundaries.json": T + 'rel(area.t)["boundary"="administrative"]["admin_level"="8"];out geom;',
    "osm_valley_boundaries.json": T + 'rel(area.t)["boundary"="administrative"]["admin_level"="7"];out geom;',
    "osm_places.json": T + 'node(area.t)["place"~"^(city|town|village)$"];out;',  # town centres
}
FILES = {
    "sat_sentieri.kml.zip": "https://sentieri.sat.tn.it/download/sentierisat.kml.zip",
    "meteotrentino_stations.xml": "https://dati.meteotrentino.it/service.asmx/listaStazioni",
    "meteotrentino_snow_fields.xml": "https://dati.meteotrentino.it/service.asmx/listaCampiNeve",
    "gtfs_extraurbano.zip": "https://www.trentinotrasporti.it/opendata/google_transit_extraurbano_tte.zip",
    "gtfs_urbano.zip": "https://www.trentinotrasporti.it/opendata/google_transit_urbano_tte.zip",
    # Agriturismo: Open Data Trentino "Agritur attivi in Provincia di Trento" (CC BY 4.0, Servizio Agricoltura,
    # p_TN:05beb0f2-6ace-4991-838f-5fa344cfeb80). Its resource, version of 26/03/2024, was hosted on
    # trentinoagricoltura.it, which now answers 410: this is the Internet Archive copy of 15/05/2024.
    "pat_agritur_attivi.xls": "https://web.archive.org/web/20240515202340id_/http://www.trentinoagricoltura.it/"
                              "content/download/3069/23052/version/17/file/open+data+26_03_2024.xls",
}
SNOW_DAY = "https://dati.meteotrentino.it/service.asmx/rilieviNeveDiUnGiornoCsv?anno={y}&mese={m}&giorno={d}"

# Weather Points (decision of 22/11; the stations are no longer used, D4). Built by us, not downloaded:
# a grid with GRID_STEP_M spacing, keeping the nodes inside a municipality boundary of the province,
# plus the 55 snow fields, so that measured (Meteotrentino) and estimated (Open-Meteo) snow can be compared.
WEATHER_POINTS = "weather_points.json"
GRID_STEP_M = 2500
ELEVATION_API = "https://api.open-meteo.com/v1/elevation"  # up to 100 coordinates per request
# Daily observed weather (reanalysis) at every Weather Point. The forecasts were dropped on 22/11.
# 9 variables: up to 10 a request counts once against the daily limit.
OPEN_METEO = ("openmeteo_weather_points.json", "https://archive-api.open-meteo.com/v1/archive",
              "precipitation_sum,rain_sum,snowfall_sum,snow_depth_max,cloud_cover_mean,"
              "wind_speed_10m_max,wind_gusts_10m_max,temperature_2m_max,temperature_2m_min")
# Weather code (WMO) from the Historical Forecast API: the archive never gives thunderstorms (codes 95-99),
# here they appear. Only CQ8 uses it (via ferratas), so only the Weather Points within VF_RADIUS_M of a
# via ferrata (OSM via ferratas + SAT EEA segments) are downloaded.
WEATHER_CODES = ("openmeteo_weather_codes.json", "https://historical-forecast-api.open-meteo.com/v1/forecast",
                 "weather_code")
VF_RADIUS_M = 2000  # > half the grid diagonal (1768 m): the nearest node of every vertex is kept


def get(url, data=None, timeout=300):
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=UA), timeout=timeout) as r:
        return r.read()


def save(name, content):
    (RAW / name).write_bytes(content)
    print(f"  saved {name} ({len(content) // 1024} KB)")


def overpass(name, query, rounds=3):
    """Public Overpass servers are often overloaded: try every mirror, up to 3 rounds."""
    data = urllib.parse.urlencode({"data": query}).encode()
    for n in range(rounds):
        for url in OVERPASS_MIRRORS:
            try:
                return save(name, get(url, data))
            except OSError as err:
                print(f"  {url} failed ({err})")
        if n + 1 < rounds:
            print("  all mirrors failed, retrying in 2 minutes")
            time.sleep(120)
    print(f"  SKIPPED {name}: run the script again later")


def snow_history(name):
    """One request per day; the daily CSVs are concatenated with the header kept once."""
    day, end, out = date.fromisoformat(WINDOW[0]), date.fromisoformat(WINDOW[1]), []
    while day <= end:
        lines = get(SNOW_DAY.format(y=day.year, m=day.month, d=day.day), timeout=60).splitlines(keepends=True)
        out += lines if not out else lines[1:]
        day += timedelta(days=1)
        time.sleep(0.2)
    save(name, b"".join(out))


def utm32_to_wgs84(easting, northing):
    """UTM zone 32N -> (lat, lon), Snyder's inverse formulas (error < 1 m). Same function as in
    clean_data.py, where it is checked on the Meteotrentino stations."""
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
    return round(math.degrees(lat), 6), round(math.degrees(lon), 6)


def boundary_segments():
    """Segments of every municipality boundary (outer and inner ways), with the bounding box.
    The even-odd rule works on the unordered segments, so the rings need not be assembled."""
    out = []
    for rel in json.loads((RAW / "osm_municipality_boundaries.json").read_bytes())["elements"]:
        segs = []
        for m in rel.get("members", []):
            if m.get("type") == "way" and m.get("role") in ("outer", "inner") and m.get("geometry"):
                g = m["geometry"]
                segs += [(g[i]["lon"], g[i]["lat"], g[i + 1]["lon"], g[i + 1]["lat"]) for i in range(len(g) - 1)]
        if segs:
            xs, ys = [s[0] for s in segs], [s[1] for s in segs]
            out.append(((min(xs), min(ys), max(xs), max(ys)), segs))
    return out


def inside(lon, lat, boundaries):
    for (x0, y0, x1, y1), segs in boundaries:
        if not (x0 <= lon <= x1 and y0 <= lat <= y1):
            continue
        odd = False
        for ax, ay, bx, by in segs:
            if (ay > lat) != (by > lat) and lon < ax + (lat - ay) * (bx - ax) / (by - ay):
                odd = not odd
        if odd:
            return True
    return False


def elevations(points, batch=100, pause=15):
    """Terrain elevation (Copernicus DEM 90 m) of each point, from the Open-Meteo elevation API.
    Every coordinate counts as one call against the free-tier limit of 600 calls/minute: with one
    second between batches of 100 the limit was hit (429 on 11/12), so a batch goes every `pause`
    seconds (400 calls/minute) and a 429 is retried after a minute."""
    out = []
    for i in range(0, len(points), batch):
        b = points[i:i + batch]
        q = urllib.parse.urlencode({"latitude": ",".join(str(p["latitude"]) for p in b),
                                    "longitude": ",".join(str(p["longitude"]) for p in b)})
        for attempt in range(5):
            try:
                out += json.loads(get(f"{ELEVATION_API}?{q}", timeout=60))["elevation"]
                break
            except urllib.error.HTTPError as err:
                if err.code != 429 or attempt == 4:
                    raise
                reason = err.read()[:200].decode(errors="replace")
                print(f"  elevation API rate limit ({reason!r}), waiting 1 minute")
                time.sleep(60)
        print(f"  elevation: {len(out)}/{len(points)} points")
        if i + batch < len(points):
            time.sleep(pause)
    return out


def weather_points(name):
    """Model points: grid nodes every GRID_STEP_M metres inside the province (local equirectangular
    projection, error < 0.5% over Trentino). Snow fields: Meteotrentino listaCampiNeve, where the
    labels are swapped (utmlat holds the easting, utmlon the northing)."""
    if not (RAW / "osm_municipality_boundaries.json").exists():
        return print(f"  SKIPPED {name}: needs osm_municipality_boundaries.json, run the script again")
    boundaries = boundary_segments()
    x0 = min(b[0][0] for b in boundaries); y0 = min(b[0][1] for b in boundaries)
    x1 = max(b[0][2] for b in boundaries); y1 = max(b[0][3] for b in boundaries)
    dy = GRID_STEP_M / 111320
    dx = GRID_STEP_M / (111320 * math.cos(math.radians((y0 + y1) / 2)))
    grid = []
    for row in range(int((y1 - y0) / dy) + 1):
        for col in range(int((x1 - x0) / dx) + 1):
            lat, lon = y0 + (row + 0.5) * dy, x0 + (col + 0.5) * dx
            if inside(lon, lat, boundaries):
                grid.append({"pointId": f"G{row:03d}-{col:03d}", "kind": "model point",
                             "latitude": round(lat, 6), "longitude": round(lon, 6)})
    print(f"  {len(grid)} grid nodes inside the province; asking their elevation")
    for p, ele in zip(grid, elevations(grid)):
        p["elevation"] = ele

    ns = {"m": "http://www.meteotrentino.it/"}
    fields = []
    for a in ET.parse(RAW / "meteotrentino_snow_fields.xml").getroot().iter():
        code = a.findtext("m:codice", namespaces=ns)
        if code is None or a.findtext("m:utmlat", namespaces=ns) is None:
            continue
        lat, lon = utm32_to_wgs84(float(a.findtext("m:utmlat", namespaces=ns)),
                                  float(a.findtext("m:utmlon", namespaces=ns)))
        fields.append({"pointId": code.strip(), "kind": "snow field", "latitude": lat, "longitude": lon,
                       "elevation": float(a.findtext("m:quota", namespaces=ns)),
                       "snowFieldCode": code.strip(), "snowFieldName": (a.findtext("m:nome", namespaces=ns) or "").strip()})
    print(f"  {len(fields)} snow fields")
    save(name, json.dumps(grid + fields, ensure_ascii=False, indent=1).encode())


def via_ferrata_vertices():
    """(lon, lat) of every vertex of the via ferratas: OSM ways and relations ("out geom") and the SAT
    segments graded EEA."""
    pts = []
    for e in json.loads((RAW / "osm_via_ferrata.json").read_bytes())["elements"]:
        for g in e.get("geometry") or []:
            pts.append((g["lon"], g["lat"]))
        for m in e.get("members") or []:
            for g in m.get("geometry") or []:
                pts.append((g["lon"], g["lat"]))
    with zipfile.ZipFile(RAW / "sat_sentieri.kml.zip") as z:
        kml = z.read(z.namelist()[0]).decode("utf-8", "ignore")
    for pm in kml.split("<Placemark")[1:]:
        grade = re.search(r'name="difficolta">([^<]*)<', pm)
        if grade and grade.group(1).startswith("EEA"):
            for coords in re.findall(r"<coordinates>([^<]*)</coordinates>", pm):
                for xyz in coords.split():
                    lon, lat = xyz.split(",")[:2]
                    pts.append((float(lon), float(lat)))
    return pts


def near_via_ferratas(points, radius=VF_RADIUS_M):
    """The Weather Points within `radius` metres of a via ferrata vertex (the grid step is 2.5 km, so this
    radius > 1768 m always keeps the node nearest to the start and to the highest point of every via ferrata)."""
    vertices = via_ferrata_vertices()
    keep = []
    for p in points:
        cy = math.cos(math.radians(p["latitude"])) * 111320
        for lon, lat in vertices:
            dx, dy = (lon - p["longitude"]) * cy, (lat - p["latitude"]) * 111320
            if dx * dx + dy * dy <= radius * radius:
                keep.append(p)
                break
    print(f"  {len(keep)} of {len(points)} Weather Points within {radius} m of a via ferrata")
    return keep


def open_meteo(name, url, variables, batch=20, pause=400, only=None):
    """Open-Meteo free tier: 600 weighted calls/minute, 5000/hour, 10000/day; one year at one point
    costs ~26, so a batch of 20 points costs ~520. `pause` keeps under the hourly limit (9 batches/hour);
    the daily limit allows ~19 batches, so ~1060 points take three days. Progress is saved after every
    batch in <name>.partial; when the daily limit is reached the script stops and the next run resumes."""
    if not (RAW / WEATHER_POINTS).exists():
        return print(f"  SKIPPED {name}: needs {WEATHER_POINTS}")
    points = json.loads((RAW / WEATHER_POINTS).read_bytes())
    if only:
        points = only(points)
    partial = RAW / (name + ".partial")
    out = json.loads(partial.read_bytes()) if partial.exists() else []
    done = {r["point_id"] for r in out}
    todo_points = [p for p in points if p["pointId"] not in done]
    if done:
        print(f"  resuming: {len(done)}/{len(points)} points already downloaded")
    for i in range(0, len(todo_points), batch):
        b = todo_points[i:i + batch]
        q = urllib.parse.urlencode({"latitude": ",".join(str(p["latitude"]) for p in b),
                                    "longitude": ",".join(str(p["longitude"]) for p in b),
                                    "elevation": ",".join(str(p["elevation"]) for p in b),
                                    "start_date": WINDOW[0], "end_date": WINDOW[1],
                                    "daily": variables, "timezone": "Europe/Rome"})
        for attempt in range(12):
            try:
                resp = json.loads(get(f"{url}?{q}", timeout=180))
                break
            except urllib.error.HTTPError as err:
                if err.code != 429:
                    raise
                reason = err.read()[:200].decode(errors="replace")
                if "daily" in reason.lower():
                    print(f"  daily limit reached: {len(out)}/{len(points)} points saved in {partial.name}; "
                          f"run the script again tomorrow")
                    return
                print(f"  rate limit ({reason!r}), waiting 10 minutes")
                time.sleep(600)
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as err:
                # no network (Wi-Fi down, Mac just woken up) or a dropped connection: the batch is asked again
                # (crash of 11/12 at 320 points, DNS error); after 12 failures in a row the script stops
                print(f"  network error ({err}), retrying in 5 minutes")
                time.sleep(300)
        else:
            raise SystemExit(f"could not download {name}: progress kept in {partial.name}")
        for p, r in zip(b, resp if isinstance(resp, list) else [resp]):
            out.append({"point_id": p["pointId"], **r})  # keeps the link to the Weather Point
        partial.write_bytes(json.dumps(out).encode())
        print(f"  {name}: {len(out)}/{len(points)} points")
        if i + batch < len(todo_points):
            time.sleep(pause)
    save(name, json.dumps(out).encode())
    partial.unlink(missing_ok=True)


OSRM = "https://router.project-osrm.org/table/v1/driving/"  # public demo server: one request per second at most
CAR_JOURNEYS = "osrm_car_journeys.json"
CAR_RADIUS_M = 1000  # parkings within this distance of a via ferrata; Phase 4 keeps those near its start


def municipality_centres():
    """Name, osmId and position of the 166 municipalities: the admin_centre node, else the label node,
    else the middle of the bounding box."""
    out = []
    for e in json.loads((RAW / "osm_municipality_boundaries.json").read_bytes())["elements"]:
        nodes = {m.get("role"): m for m in e["members"] if m["type"] == "node" and "lat" in m}
        c, b = nodes.get("admin_centre") or nodes.get("label"), e["bounds"]
        lat, lon = (c["lat"], c["lon"]) if c else ((b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2)
        out.append({"name": e["tags"]["name"], "osmId": f"relation/{e['id']}", "lat": lat, "lon": lon})
    return out


def parkings_near_via_ferratas(radius=CAR_RADIUS_M):
    """The OSM parkings within `radius` metres of a via ferrata vertex (OSM + SAT EEA)."""
    kx, ky = 111320 * math.cos(math.radians(46.0)), 111320
    grid = {}
    for lon, lat in via_ferrata_vertices():
        grid.setdefault((int(lon * kx // radius), int(lat * ky // radius)), []).append((lon * kx, lat * ky))
    keep = []
    for e in json.loads((RAW / "osm_parking.json").read_bytes())["elements"]:
        lat, lon = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        x, y = lon * kx, lat * ky
        cx, cy = int(x // radius), int(y // radius)
        if any(math.hypot(x - a, y - b) <= radius for dx in (-1, 0, 1) for dy in (-1, 0, 1)
               for a, b in grid.get((cx + dx, cy + dy), ())):
            keep.append({"osmId": f"{e['type']}/{e['id']}", "lat": lat, "lon": lon})
    return keep


def car_journeys(name, sources=20, destinations=180):
    """Car Journeys for CQ9 ("which via ferratas can I reach in less than X minutes by car from municipality
    Y?"): driving time (s) and distance (m) from the centre of every municipality to every parking within
    CAR_RADIUS_M of a via ferrata, from the OSRM demo server (OpenStreetMap roads). The matrix is asked in
    blocks of `sources` x `destinations`, one request per second as the server's usage policy asks."""
    origins, dests = municipality_centres(), parkings_near_via_ferratas()
    print(f"  {len(origins)} municipalities x {len(dests)} parkings within {CAR_RADIUS_M} m of a via ferrata")
    durations = [[None] * len(dests) for _ in origins]
    distances = [[None] * len(dests) for _ in origins]
    for i in range(0, len(origins), sources):
        for j in range(0, len(dests), destinations):
            src, dst = origins[i:i + sources], dests[j:j + destinations]
            url = (OSRM + ";".join(f"{p['lon']:.6f},{p['lat']:.6f}" for p in src + dst)
                   + "?sources=" + ";".join(map(str, range(len(src))))
                   + "&destinations=" + ";".join(map(str, range(len(src), len(src) + len(dst))))
                   + "&annotations=duration,distance")
            for attempt in range(3):
                try:
                    r = json.loads(get(url, timeout=120))
                    break
                except OSError as err:
                    print(f"  OSRM failed ({err}), retrying in 30 s")
                    time.sleep(30)
            else:
                return print(f"  SKIPPED {name}: run the script again later")
            assert r["code"] == "Ok", r.get("message")
            for a, (drow, lrow) in enumerate(zip(r["durations"], r["distances"])):
                durations[i + a][j:j + len(dst)] = drow
                distances[i + a][j:j + len(dst)] = lrow
            # how far OSRM had to move each point to reach a road open to cars (metres)
            for p, w in zip(src + dst, r["sources"] + r["destinations"]):
                p["snapDistance"] = w["distance"]
            time.sleep(1)
    save(name, json.dumps({"source": OSRM + " (profile driving, OpenStreetMap roads)", "radius_m": CAR_RADIUS_M,
                           "units": {"durations": "s", "distances": "m", "snapDistance": "m"}, "origins": origins,
                           "destinations": dests, "durations": durations, "distances": distances}).encode())


def summary():
    """Count what is in raw/ (used for the numbers in information_gathering.md)."""
    for p in sorted(RAW.iterdir()):
        n = ""
        if p.name.startswith("osm_"):
            els = json.loads(p.read_bytes())["elements"]
            no_pos = sum(1 for e in els if not ({"lat", "center", "geometry", "bounds"} & e.keys()))
            n = f"{len(els)} elements" + (f", {no_pos} WITHOUT COORDINATES" if no_pos else "")
        elif p.name.startswith("openmeteo_"):
            d = json.loads(p.read_bytes())
            n = f"{len(d)} locations x {len(d[0]['daily']['time'])} days" if d else "empty"
        elif p.name == CAR_JOURNEYS:
            d = json.loads(p.read_bytes())
            empty = sum(v is None for row in d["durations"] for v in row)
            n = f"{len(d['origins'])} municipalities x {len(d['destinations'])} parkings, {empty} without a route"
        elif p.name == WEATHER_POINTS:
            d = json.loads(p.read_bytes())
            n = ", ".join(f"{sum(1 for x in d if x['kind'] == k)} {k}s" for k in ("model point", "snow field"))
        elif p.suffix == ".csv":
            n = f"{len(p.read_bytes().splitlines()) - 1} rows"
        print(f"{p.name:34} {p.stat().st_size // 1024:>7} KB  {n}")


def todo(name):
    if (RAW / name).exists():
        return False
    print(f"downloading {name}")
    return True


def main():
    RAW.mkdir(exist_ok=True)
    for name, url in FILES.items():
        if todo(name):
            save(name, get(url))
    if todo("meteotrentino_snow_history.csv"):
        snow_history("meteotrentino_snow_history.csv")
    for name, query in OVERPASS.items():
        if todo(name):
            overpass(name, query)
    needs = ["osm_municipality_boundaries.json", "osm_parking.json", "osm_via_ferrata.json", "sat_sentieri.kml.zip"]
    if all((RAW / n).exists() for n in needs) and todo(CAR_JOURNEYS):
        car_journeys(CAR_JOURNEYS)
    if todo(WEATHER_POINTS):  # needs the municipality boundaries and the snow fields
        weather_points(WEATHER_POINTS)
    if todo(OPEN_METEO[0]):  # it takes about three days, resumed at every run
        open_meteo(*OPEN_METEO)
    if (RAW / OPEN_METEO[0]).exists() and todo(WEATHER_CODES[0]):  # after the archive: same daily limit
        open_meteo(*WEATHER_CODES, only=near_via_ferratas)
    summary()
    missing = [n for n in [*OVERPASS, *FILES, "meteotrentino_snow_history.csv", CAR_JOURNEYS, WEATHER_POINTS,
                           OPEN_METEO[0], WEATHER_CODES[0]]
               if not (RAW / n).exists()]
    if missing:
        raise SystemExit(f"missing: {missing}")


if __name__ == "__main__":
    summary() if "--summary" in sys.argv else main()
