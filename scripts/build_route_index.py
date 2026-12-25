"""Build data/route_index.json from the GTFS feed (standard library only).

For every route in processed_trips.geojson this stores its stops in order, each
stop's distance along the line, and travel times and headways per time of day,
so the browser does not have to compute any of it.

The GTFS sequences skip some stops that lie right on the line (City Market is
missing from several City Market routes, for example). Those are added, with
their times interpolated by distance.

Usage (from anywhere): python3 scripts/build_route_index.py
"""
import csv
import io
import json
import math
import zipfile
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
EARTH_KM = 6371.0088  # same radius as Turf.js, so distances agree with lineSliceAlong
MAX_SNAP_KM = 0.006        # tolerance for stops listed in GTFS
MAX_EXTRA_STOP_KM = 0.005  # stops this close to the line are added when GTFS skips them


def seconds(hms):
    h, m, s = hms.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def haversine(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (*a[:2], *b[:2]))
    x = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(x))


def passes(line, cumulative, point, max_km=MAX_SNAP_KM):
    """Closest position (km) for each separate time the line passes the point."""
    k = math.radians(1) * EARTH_KM
    kx = k * math.cos(math.radians(point[1]))
    runs, current = [], []
    for i, (a, b) in enumerate(zip(line, line[1:])):
        ax, ay = (a[0] - point[0]) * kx, (a[1] - point[1]) * k
        dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * k
        length2 = dx * dx + dy * dy
        t = max(0, min(1, -(ax * dx + ay * dy) / length2)) if length2 else 0
        dist = math.hypot(ax + t * dx, ay + t * dy)
        if dist <= max_km:
            current.append((dist, cumulative[i] + t * (cumulative[i + 1] - cumulative[i])))
        elif current:
            runs.append(min(current))
            current = []
    if current:
        runs.append(min(current))
    return [km for _, km in runs]


def time_at(km, known_km, known_minutes):
    """Interpolate by distance; beyond either end, use the route's average speed."""
    pace = (known_minutes[-1] - known_minutes[0]) / (known_km[-1] - known_km[0])
    if km <= known_km[0]:
        return known_minutes[0] - (known_km[0] - km) * pace
    if km >= known_km[-1]:
        return known_minutes[-1] + (km - known_km[-1]) * pace
    i = next(i for i, k in enumerate(known_km) if k >= km)
    share = (km - known_km[i - 1]) / (known_km[i] - known_km[i - 1])
    return known_minutes[i - 1] + share * (known_minutes[i] - known_minutes[i - 1])


def main():
    with zipfile.ZipFile(DATA / "gtfs.zip") as z:
        def table(name):
            with z.open(name) as f:
                return list(csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")))
        routes = {r["route_id"]: r["route_long_name"] for r in table("routes.txt")}
        trips, stop_times, frequencies = table("trips.txt"), table("stop_times.txt"), table("frequencies.txt")

    stops = {str(f["properties"]["gid"]): f["geometry"]["coordinates"]
             for f in json.loads((DATA / "processed_stops.geojson").read_text())["features"]}
    features = {(f["properties"]["route_long"], f["properties"]["direction_id"]): f
                for f in json.loads((DATA / "processed_trips.geojson").read_text())["features"]}

    times = defaultdict(list)
    for s in stop_times:
        times[s["trip_id"]].append((int(s["stop_sequence"]), s["stop_id"], seconds(s["departure_time"])))
    freq = {f["trip_id"]: f for f in frequencies}
    periods = sorted({f["start_time"] for f in frequencies})

    by_route = defaultdict(dict)
    for t in trips:
        key = routes[t["route_id"]], t["direction_id"]
        by_route[key][freq[t["trip_id"]]["start_time"]] = t["trip_id"]

    out = {}
    for key, feature in features.items():
        line = feature["geometry"]["coordinates"]
        cumulative = [0.0]
        for a, b in zip(line, line[1:]):
            cumulative.append(cumulative[-1] + haversine(a, b))

        ids, km, minutes, headways = None, [], [], []
        for period in periods:
            trip_id = by_route[key][period]
            rows = sorted(times[trip_id])
            sequence = [r[1] for r in rows]
            if ids not in (None, sequence):
                raise ValueError(f"{key}: stop sequence differs between periods")
            ids = sequence
            minutes.append([r[2] / 60 for r in rows])
            headways.append(round(int(freq[trip_id]["headway_secs"]) / 60, 2))

        for stop_id in ids:
            previous = km[-1] if km else -1
            position = next((p for p in passes(line, cumulative, stops[stop_id]) if p > previous), None)
            if position is None:
                raise ValueError(f"{key}: stop {stop_id} is not on the line in sequence order")
            km.append(position)

        served = list(zip(km, ids))
        for stop_id in stops.keys() - set(ids):
            positions = passes(line, cumulative, stops[stop_id], MAX_EXTRA_STOP_KM)
            if positions:
                served.append((positions[0], stop_id))
        served.sort(key=lambda s: (s[0], int(s[1])))
        minutes = [[time_at(k, km, m) for k, _ in served] for m in minutes]

        out[feature["properties"]["gid"]] = {
            "stops": [int(i) for _, i in served],
            "km": [round(k, 4) for k, _ in served],
            "minutes": [[round(t - m[0], 2) for t in m] for m in minutes],
            "headways": headways,
        }

    target = DATA / "route_index.json"
    target.write_text(json.dumps({"periods": periods, "routes": out}, separators=(",", ":")) + "\n")
    print(f"Wrote {target} ({len(out)} routes)")


if __name__ == "__main__":
    main()
