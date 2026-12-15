#!/usr/bin/env python3
"""Entity Definition (Phase 4) - Public Transport Journeys by bus (CQ30, CQ34), from the GTFS timetables.

Writes karma_input/PublicTransportJourney_bus.csv: from, to, travelTime (minutes), transfers. The cable car
rides are in Phase 2 (public_transport_journeys.csv).

  from   the main bus stop of every municipality: the one with most buses on DAY
  to     for every start of a trail, the bus stop near it (isNear.csv) that is reached first from there

A journey is the fastest one of the day, changes and waiting included (at least 1 minute: the
timetables are in whole minutes). One day stands for all (team decision of
15/12): an ordinary Saturday, because hikes are made at the weekend.

TODO, after the first version of the project: the timetables in raw/ go from September 2026 to June 2027, so the
summer buses are missing. Download the summer GTFS, set DAY to a summer Saturday and run the script again.

    python3 derived_properties.py   # first: it writes isNear.csv
    python3 bus_journeys.py
"""
import csv
import io
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date
from math import cos, hypot, radians
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "Phase 1 - Purpose Definition" / "information_gathering" / "raw"
CLEANED = HERE.parent / "Phase 2 - Language Definition" / "data_layer" / "cleaned"
OUT = HERE / "karma_input"

DAY = date(2027, 5, 15)   # Saturday, with the usual number of buses, after the ski season
FEEDS = ("extraurbano", "urbano")
BUS = "3"                 # GTFS route_type: the Trento-Malé railway and the Sardagna cable car are left out
MAX_BUSES = 4             # at most 3 transfers
CHANGE_MIN = 2            # minutes to change bus at the same stop
WALK_M, WALK_MIN = 200, 5  # a change can also be at another stop within 200 m (often the one across the road)
INF = float("inf")


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def gtfs(feed):
    with zipfile.ZipFile(RAW / f"gtfs_{feed}.zip") as z:
        return {n: list(csv.DictReader(io.TextIOWrapper(z.open(n + ".txt"), "utf-8-sig")))
                for n in ("calendar", "calendar_dates", "routes", "trips", "stops", "stop_times")}


def minutes(hhmmss):
    h, m, s = hhmmss.split(":")
    return int(h) * 60 + int(m) + int(s) / 60


def bus_trips():
    """Position of every stop, and the bus trips of DAY as lists of (stop, arrival, departure)."""
    day, weekday, position, trips = DAY.strftime("%Y%m%d"), DAY.strftime("%A").lower(), {}, []
    for feed in FEEDS:
        g = gtfs(feed)
        running = {c["service_id"] for c in g["calendar"] if c[weekday] == "1" and c["start_date"] <= day <= c["end_date"]}
        for x in g["calendar_dates"]:
            if x["date"] == day:
                (running.add if x["exception_type"] == "1" else running.discard)(x["service_id"])
        buses = {r["route_id"] for r in g["routes"] if r["route_type"] == BUS}
        calls = {t["trip_id"]: [] for t in g["trips"] if t["service_id"] in running and t["route_id"] in buses}
        for s in g["stop_times"]:
            if s["trip_id"] in calls and s["arrival_time"]:  # 33 intermediate calls have no time
                calls[s["trip_id"]].append((int(s["stop_sequence"]), f"gtfs:{feed}:{s['stop_id']}",
                                            minutes(s["arrival_time"]), minutes(s["departure_time"])))
        trips += [[c[1:] for c in sorted(v)] for v in calls.values() if len(v) > 1]
        position.update({f"gtfs:{feed}:{s['stop_id']}": (float(s["stop_lat"]), float(s["stop_lon"])) for s in g["stops"]})
        print(f"  {feed}: {len(calls)} bus trips on {DAY}")
    return position, trips


def patterns(trips):
    """Trips with the same stops, sorted by time, none overtaking another: the next bus at a stop is found by
    bisection."""
    groups = defaultdict(list)
    for t in trips:
        groups[tuple(c[0] for c in t)].append(([c[1] for c in t], [c[2] for c in t]))
    out = []
    for stops, runs in groups.items():
        lines = []
        for run in sorted(runs, key=lambda r: r[1]):
            for line in lines:
                if all(a <= b for a, b in zip(line[-1][1], run[1])) and all(a <= b for a, b in zip(line[-1][0], run[0])):
                    line.append(run)
                    break
            else:
                lines.append([run])
        for line in lines:
            out.append((stops, [r[0] for r in line], [[r[1][i] for r in line] for i in range(len(stops))]))
    return out


def neighbours(position, used):
    """Stops within WALK_M of each other."""
    ky, kx = 111320, 111320 * cos(radians(46.1))
    cells, out = defaultdict(list), {}
    for s in used:
        y, x = position[s][0] * ky, position[s][1] * kx
        cells[int(x // WALK_M), int(y // WALK_M)].append((s, x, y))
    for (cx, cy), group in cells.items():
        around = [p for dx in (-1, 0, 1) for dy in (-1, 0, 1) for p in cells.get((cx + dx, cy + dy), ())]
        for s, x, y in group:
            out[s] = [q for q, a, b in around if q != s and hypot(a - x, b - y) <= WALK_M]
    return out


def fastest(origin, lines, at, near, departures):
    """{stop: (minutes, transfers)} of the fastest journey of the day from origin. Range RAPTOR (Delling et al.,
    2012): the departures are tried from the last to the first, keeping what later ones found, so an earlier
    departure counts only where it arrives earlier. Round k = journeys with k buses."""
    starts = set(departures[origin]) | {t - WALK_MIN for n in near[origin] for t in departures[n]}
    ready = [defaultdict(lambda: INF) for _ in range(MAX_BUSES + 1)]    # when the next bus can be taken
    arrival = [defaultdict(lambda: INF) for _ in range(MAX_BUSES + 1)]  # when a bus arrives, with at most k buses
    best = {}
    for start in sorted(starts, reverse=True):
        ready[0][origin] = start
        for n in near[origin]:
            ready[0][n] = start + WALK_MIN
        marked = {origin, *near[origin]}
        for k in range(1, MAX_BUSES + 1):
            first = {}  # line -> first stop where it can be taken
            for s in marked:
                for line, i in at[s]:
                    if i < first.get(line, INF):
                        first[line] = i
            marked, before, arr, rdy = set(), ready[k - 1], arrival[k], ready[k]
            for line, i0 in first.items():
                stops, arrivals, by_stop = lines[line]
                run = len(arrivals)
                for i in range(i0, len(stops)):
                    s = stops[i]
                    if run < len(arrivals):
                        a = arrivals[run][i]
                        if a < arr[s]:
                            for j in range(k, MAX_BUSES + 1):
                                if a < arrival[j][s]:
                                    arrival[j][s] = a
                            if a - start < best.get(s, (INF,))[0]:
                                best[s] = (a - start, k - 1)
                            for q, t in ((s, a + CHANGE_MIN), *((n, a + WALK_MIN) for n in near[s])):
                                if t < rdy[q]:
                                    rdy[q] = t
                                    marked.add(q)
                    if before[s] < INF:
                        run = min(run, bisect_left(by_stop[i], before[s]))
            if not marked:
                break
    return best


def main():
    position, trips = bus_trips()
    lines = patterns(trips)
    at, departures = defaultdict(list), defaultdict(list)
    for n, (stops, _, by_stop) in enumerate(lines):
        for i, s in enumerate(stops[:-1]):
            at[s].append((n, i))
            departures[s] += by_stop[i]
    near = neighbours(position, {s for t in trips for s, _, _ in t})

    stops = {s["placeId"]: s for s in read(CLEANED / "public_transport_stops.csv") if s["kind"] == "bus stop"}
    main_stop = {}
    for s in sorted(stops, key=lambda s: (-len(departures.get(s, ())), s)):
        if departures.get(s):
            main_stop.setdefault(stops[s]["locatedIn"], s)
    trail_starts, ends = {t["startsAt"] for t in read(CLEANED / "trails.csv")}, defaultdict(list)
    for p in read(OUT / "isNear.csv"):
        if p["placeA"] in trail_starts and p["placeB"] in stops:
            ends[p["placeA"]].append(p["placeB"])
    print(f"  {len(lines)} lines; main stop of {len(main_stop)} municipalities; {len(ends)} trail starts near a bus stop")

    rows, reached, from_ = {}, set(), Counter()
    for municipality, a in sorted(main_stop.items()):
        times = fastest(a, lines, at, near, departures)
        for start, candidates in ends.items():
            found = [(*times[b], b) for b in candidates if b in times and b != a]
            if found:
                t, transfers, b = min(found)
                rows[a, b] = {"from": a, "to": b, "travelTime": max(1, round(t)), "transfers": transfers}
                reached.add(start)
                from_[municipality] += 1
    with open(OUT / "PublicTransportJourney_bus.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["from", "to", "travelTime", "transfers"])
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))
    print(f"  trail starts reached by bus from at least one municipality: {len(reached)} of {len(ends)}")
    print(f"  transfers: {dict(sorted(Counter(r['transfers'] for r in rows.values()).items()))}")
    print(f"  -> PublicTransportJourney_bus.csv: {len(rows)} rows")


if __name__ == "__main__":
    main()
