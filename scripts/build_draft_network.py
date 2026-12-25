"""Turn the draft routes in the planning GeoPackage into routes the app can compare.

For each route in `route_working_segments` this:
  - joins its segments, bridging gaps up to 100 m
  - builds an outbound and an inbound path that follow one-way roads
  - matches stops along each path, on the left where the two sides are separate
  - puts the stops in order, and marks stretches that still need stops

Stops come from today's network, `transit_stops` and `interchanges`. Where there
are none for 800 m, assumed stops fill the gap so that routes can be compared.

The GeoPackage is only read, never changed. Next to it this writes
draft_network.json (for compare_networks.js), and draft_routes.geojson and
draft_stops.geojson to check in QGIS. Standard library only.

Usage: python3 scripts/build_draft_network.py [planning.gpkg] [output folder]
"""
import heapq
import json
import math
import re
import sqlite3
import struct
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOIN_KM = 0.1             # bridge gaps between segments up to this long
MIN_PIECE_KM = 1.5        # ignore shorter disconnected pieces
TERMINUS_KM = 0.15        # either direction may start or end this close to a terminus
WRONG_WAY_COST = 10       # avoid driving against a one-way road unless nothing else connects
GAP_COST = 20             # and avoid jumping between segments even more
UNUSED_REPORT_KM = 0.5    # terminus loops and roundabouts usually leave out less than this
ON_ROAD_KM = 0.005        # stops drawn on the road line (carriageways can be only 7 m apart)
ROADSIDE_KM = 0.03        # stops drawn beside the road: only those on the left
INTERCHANGE_KM = 0.05     # interchanges serve both directions
MAX_STOP_GAP_KM = 0.8
ASSUMED_SPACING_KM = 0.4
KM_PER_DEG = 111.195
KX = KM_PER_DEG * math.cos(math.radians(15.4))  # longitude scale at Lusaka


def dist(a, b):
    return math.hypot((a[0] - b[0]) * KX, (a[1] - b[1]) * KM_PER_DEG)


def dist_to_segment(p, a, b):
    ax, ay = (a[0] - p[0]) * KX, (a[1] - p[1]) * KM_PER_DEG
    dx, dy = (b[0] - a[0]) * KX, (b[1] - a[1]) * KM_PER_DEG
    length2 = dx * dx + dy * dy
    t = max(0, min(1, -(ax * dx + ay * dy) / length2)) if length2 else 0
    return math.hypot(ax + t * dx, ay + t * dy)


def parse_geometry(blob):
    """GeoPackage point or (multi)line to nested (lon, lat) tuples."""
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]

    def read(o):
        order = "<" if blob[o] else ">"
        kind = struct.unpack_from(order + "I", blob, o + 1)[0]
        o += 5
        dims = {0: 2, 1: 3, 2: 3, 3: 4}[kind // 1000]
        if kind % 1000 == 1:
            return struct.unpack_from(f"{order}{dims}d", blob, o)[:2], o + 8 * dims
        count = struct.unpack_from(order + "I", blob, o)[0]
        o += 4
        items = []
        for _ in range(count):
            if kind % 1000 == 2:
                items.append(struct.unpack_from(f"{order}{dims}d", blob, o)[:2])
                o += 8 * dims
            else:
                item, o = read(o)
                items.append(item)
        return items, o

    return read(8 + envelope)[0]


def is_left(p, a, b):
    """Is p on the left when travelling from a to b? Zambia drives on the left."""
    return (b[0] - a[0]) * (p[1] - a[1]) > (b[1] - a[1]) * (p[0] - a[0])


def node(v):
    return round(v[0], 6), round(v[1], 6)


def build_graph(segments, travel):
    """Graph for one direction of travel: graph[a][b] = (cost, km, kind).

    `segments` are (line, oneway, direction). A one-way road, or one marked for the
    other direction of travel, can still be used but at a high cost, so that an
    unfinished drawing gives a path and a warning instead of nothing.
    """
    graph = defaultdict(dict)

    def link(a, b, km, kind):
        if a == b:
            return
        cost = km * {"road": 1, "wrong way": WRONG_WAY_COST, "gap": GAP_COST}[kind]
        if b not in graph[a] or cost < graph[a][b][0]:
            graph[a][b] = (cost, km, kind)

    for line, oneway, direction in segments:
        usable = direction in (None, "", "both", travel)
        for a, b in zip(line, line[1:]):
            km = dist(a, b)
            link(node(a), node(b), km, "road" if usable and oneway != "T" else "wrong way")
            link(node(b), node(a), km, "road" if usable and oneway != "F" else "wrong way")

    lines = [s[0] for s in segments]
    for i, line in enumerate(lines):
        for end in (line[0], line[-1]):
            for j, other in enumerate(lines):
                if i == j:
                    continue
                gap, a, b = min((dist_to_segment(end, a, b), a, b) for a, b in zip(other, other[1:]))
                if gap <= JOIN_KM:
                    nearest = min((a, b), key=lambda v: dist(end, v))
                    km = dist(end, nearest)
                    link(node(end), node(nearest), km, "gap")
                    link(node(nearest), node(end), km, "gap")
    return graph


def shortest(graph, starts, weight=0):
    """Dijkstra from {node: initial cost}. weight 0 uses cost, 1 uses plain km."""
    best, previous = dict(starts), {}
    queue = [(d, u) for u, d in starts.items()]
    heapq.heapify(queue)
    while queue:
        d, u = heapq.heappop(queue)
        if d > best[u]:
            continue
        for v, edge in graph[u].items():
            if d + edge[weight] < best.get(v, math.inf):
                best[v], previous[v] = d + edge[weight], u
                heapq.heappush(queue, (d + edge[weight], v))
    return best, previous


def find_pieces(graph):
    """Connected pieces as (km, end A, end B, nodes), longest first."""
    left, pieces = set(graph), []
    while left:
        km, _ = shortest(graph, {min(left): 0}, 1)
        left -= set(km)
        a = max(km, key=km.get)
        km, _ = shortest(graph, {a: 0}, 1)
        b = max(km, key=km.get)
        pieces.append((km[b], a, b, set(km)))
    return sorted(pieces, key=lambda p: -p[0])


def find_path(graph, nodes, start, end):
    near = lambda point: {n: dist(n, point) for n in nodes if dist(n, point) <= TERMINUS_KM}
    starts, ends = near(start), near(end)
    cost, previous = shortest(graph, starts)
    path = [min(ends, key=lambda n: cost.get(n, math.inf) + ends[n])]
    total = cost[path[0]]
    while path[-1] in previous:
        path.append(previous[path[-1]])
    path.reverse()
    length = lambda kind: sum(graph[a][b][1] for a, b in zip(path, path[1:]) if graph[a][b][2] == kind)
    return path, {"wrong way": length("wrong way"), "gap": length("gap")}, total


def unused_parts(segments, paths):
    """Drawn road that no path uses, as lines."""
    used = {frozenset(edge) for path in paths for edge in zip(path, path[1:])}
    parts = []
    for line, _, _ in segments:
        part = []
        for a, b in zip(line, line[1:]):
            if node(a) == node(b) or frozenset((node(a), node(b))) in used:
                if len(part) > 1:
                    parts.append(part)
                part = []
            else:
                part = part or [a]
                part.append(b)
        if len(part) > 1:
            parts.append(part)
    return parts


def measure(path):
    cumulative = [0.0]
    for a, b in zip(path, path[1:]):
        cumulative.append(cumulative[-1] + dist(a, b))
    return cumulative


def match_stops(path, travel, candidates):
    """Stops served along a path, in order of travel."""
    cumulative, found = measure(path), []
    for stop in candidates:
        if stop["direction"] not in (None, "", "both", travel):
            continue
        p = stop["coord"]
        away, i = min((dist_to_segment(p, a, b), i) for i, (a, b) in enumerate(zip(path, path[1:])))
        a, b = path[i], path[i + 1]
        if stop["source"] == "interchange":
            served = away <= INTERCHANGE_KM
        else:
            served = away <= ON_ROAD_KM or (away <= ROADSIDE_KM and is_left(p, a, b))
        if served:
            along = math.sqrt(max(0, dist(p, a) ** 2 - away ** 2))
            found.append({**stop, "km": min(cumulative[i] + along, cumulative[i + 1])})
    return sorted(found, key=lambda s: (s["km"], s["id"]))


def fill_gaps(path, stops, prefix):
    """Add assumed stops where there are none, and at a terminus without one."""
    cumulative, assumed = measure(path), []

    def add(km):
        i = 0
        while i < len(path) - 2 and cumulative[i + 1] < km:
            i += 1
        step = cumulative[i + 1] - cumulative[i]
        t = (km - cumulative[i]) / step if step else 0
        a, b = path[i], path[i + 1]
        assumed.append({"id": f"{prefix}-{len(assumed) + 1}", "name": "Assumed stop", "source": "assumed", "km": km,
                        "coord": (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))})

    known, length = [s["km"] for s in stops], cumulative[-1]
    if not known or known[0] > TERMINUS_KM:
        add(0)
        known.insert(0, 0)
    if length - known[-1] > TERMINUS_KM:
        add(length)
        known.append(length)
    longest = 0
    for a, b in zip(known, known[1:]):
        longest = max(longest, b - a)
        if b - a > MAX_STOP_GAP_KM:
            parts = math.ceil((b - a) / ASSUMED_SPACING_KM)
            for n in range(1, parts):
                add(a + (b - a) * n / parts)
    return sorted(stops + assumed, key=lambda s: (s["km"], s["id"])), longest


GENERIC = {"road", "stop", "mall", "station", "roundabout", "police", "post", "hospital", "market", "complex",
           "junction", "shopping", "south", "north", "east", "west"}


def words(text):
    return {w for w in re.findall(r"[a-z0-9]{3,}", (text or "").lower())} - GENERIC


def first_terminus_is(a, b, route_name, stops):
    """Does the route name start at a rather than b? None if stop names do not tell."""
    parts = re.split(r"\s*-\s*", route_name or "")
    if len(parts) < 2:
        return None

    def away(part, end):
        return min((dist(s["coord"], end) for s in stops if words(part) & words(s["name"])), default=None)

    as_is = [away(parts[0], a), away(parts[-1], b)]
    swapped = [away(parts[0], b), away(parts[-1], a)]
    if as_is == [None, None]:
        return None
    return sum(d or 0 for d in as_is) <= sum(d or 0 for d in swapped)


def feature(kind, coordinates, properties):
    return {"type": "Feature", "properties": properties, "geometry": {"type": kind, "coordinates": coordinates}}


def write_geojson(path, features):
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")) + "\n")


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "transport" / "lusaka_transit_planning.gpkg"
    folder = Path(sys.argv[2]) if len(sys.argv) > 2 else source.parent
    if not source.exists():
        sys.exit(f"Not found: {source}")

    db = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    routes = {str(r["route_id"]): dict(r) for r in db.execute("SELECT * FROM routes")}
    segments, empty = defaultdict(list), defaultdict(int)
    for r in db.execute("SELECT route, oneway, direction, geom FROM route_working_segments"):
        if r["geom"] is None:
            empty[str(r["route"])] += 1
        else:
            segments[str(r["route"])] += [(l, r["oneway"], r["direction"]) for l in parse_geometry(r["geom"]) if len(l) > 1]

    today = json.loads((ROOT / "data" / "processed_stops.geojson").read_text())["features"]
    stops = [{"id": f"today-{f['properties']['gid']}", "name": f["properties"]["name"], "source": "today",
              "direction": None, "coord": tuple(f["geometry"]["coordinates"])} for f in today]
    for table, kind in (("transit_stops", "new"), ("interchanges", "interchange")):
        for r in db.execute(f"SELECT * FROM {table} WHERE geom IS NOT NULL"):
            r = dict(r)
            stops.append({"id": f"{kind}-{r['fid']}", "source": kind, "coord": parse_geometry(r["geom"]),
                          "name": r["public_name"] or r["name"] or f"Unnamed {kind} {r['fid']}",
                          "direction": r.get("direction")})
    db.close()

    name_of = lambda route: routes.get(route, {}).get("route_name") or f"Route {route}"
    problems = [f"route {r} ({name_of(r)}): no segments" for r in sorted(routes.keys() - segments.keys(), key=int)]
    problems += [f"route {r} ({name_of(r)}): {n} segment(s) without geometry" for r, n in empty.items()]

    network, table, unused_roads = [], [], []
    for route in sorted(segments, key=int):
        graphs = {t: build_graph(segments[route], t) for t in ("outbound", "inbound")}
        pieces = find_pieces(graphs["outbound"])
        if len(pieces) > 1:
            problems.append(f"route {route} ({name_of(route)}): {len(pieces)} disconnected pieces, "
                            + ", ".join(f"{p[0]:.1f} km" for p in pieces))
        route_paths = []
        for n, (km, a, b, nodes) in enumerate(pieces, 1):
            if km < MIN_PIECE_KM:
                continue
            build = lambda a, b: {"outbound": find_path(graphs["outbound"], nodes, a, b),
                                  "inbound": find_path(graphs["inbound"], nodes, b, a)}
            if first_terminus_is(a, b, name_of(route), stops) is False:
                a, b = b, a
            paths = build(a, b)
            if any(s[2] in ("outbound", "inbound") for s in segments[route]):
                swapped = build(b, a)  # directions marked in QGIS win over the route name
                if sum(p[2] for p in swapped.values()) < sum(p[2] for p in paths.values()):
                    paths = swapped

            for travel, (path, off_road, _) in paths.items():
                route_paths.append(path)
                piece = f"{route}.{n}"
                served, longest_gap = fill_gaps(path, match_stops(path, travel, stops), f"assumed-{piece}-{travel}")
                length = measure(path)[-1]
                count = lambda kind: sum(s["source"] == kind for s in served)
                table.append((piece, travel, f"{length:.1f}", count("today"), count("new"), count("interchange"),
                              count("assumed"), f"{longest_gap:.1f}", f"{off_road['wrong way']:.1f}", name_of(route)))
                if off_road["wrong way"] > 0.2:
                    problems.append(f"route {piece} {travel}: {off_road['wrong way']:.1f} km against a one-way road "
                                    "(the other carriageway is missing or not joined)")
                if off_road["gap"] > 0.02:
                    problems.append(f"route {piece} {travel}: jumps {off_road['gap'] * 1000:.0f} m between segments")
                details = routes.get(route, {})
                network.append({
                    "id": piece, "direction": travel, "name": name_of(route), "km": round(length, 4),
                    "headway": details.get("planned_headway_min"), "fare": details.get("planned_fare_zmw"),
                    "line": [list(p) for p in path],
                    "stops": [{"id": s["id"], "name": s["name"], "source": s["source"], "km": round(s["km"], 4),
                               "coord": [round(c, 6) for c in s["coord"]]} for s in served]})

        parts = unused_parts(segments[route], route_paths)
        unused_km = sum(measure(p)[-1] for p in parts)
        unused_roads += [feature("LineString", p, {"id": route, "direction": "unused", "name": name_of(route),
                                                  "km": round(measure(p)[-1], 4)}) for p in parts]
        if unused_km > UNUSED_REPORT_KM:
            problems.append(f"route {route} ({name_of(route)}): {unused_km:.1f} km of drawn road is not on the way "
                            "between its two ends")

    print("route  direction   km  today  new  interch.  assumed  longest gap  wrong way  name")
    for r in table:
        print(f"{r[0]:<6} {r[1]:<9} {r[2]:>5} {r[3]:>5} {r[4]:>4} {r[5]:>8} {r[6]:>9} {r[7]:>9} km {r[8]:>7} km  {r[9]}")
    print("\nTo fix in QGIS:")
    for p in problems:
        print(f"  {p}")
    lines_at = defaultdict(set)
    for r in network:
        for s in r["stops"]:
            lines_at[s["id"]].add(r["id"].split(".")[0])
    joined = [len(lines_at[s["id"]]) for s in stops if s["source"] == "interchange"]
    print(f"  interchanges on no route: {joined.count(0)}, on only one: {joined.count(1)}, of {len(joined)}")
    unused = [s["id"].split("-")[1] for s in stops if s["source"] == "new" and not lines_at[s["id"]]]
    if unused:
        print(f"  transit_stops on no route (fid): {', '.join(unused)}")

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "draft_network.json").write_text(json.dumps(network, separators=(",", ":")) + "\n")
    write_geojson(folder / "draft_routes.geojson", [
        feature("LineString", r["line"], {k: r[k] for k in ("id", "direction", "name", "km")}) for r in network] + unused_roads)
    points = {}
    for r in network:
        for order, s in enumerate(r["stops"], 1):
            point = points.setdefault(s["id"], feature("Point", s["coord"], {
                "id": s["id"], "name": s["name"], "source": s["source"], "served_by": []}))
            point["properties"]["served_by"].append(f"{r['id']} {r['direction']} #{order}")
    for point in points.values():
        point["properties"]["served_by"] = "; ".join(point["properties"]["served_by"])
    write_geojson(folder / "draft_stops.geojson", list(points.values()))
    print(f"\nWrote draft_network.json, draft_routes.geojson and draft_stops.geojson to {folder}")


if __name__ == "__main__":
    main()
