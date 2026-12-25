"""Turn the draft routes in the planning GeoPackage into lines the router can use.

Reads `route_working_segments`, joins segments up to 100 m apart, and writes one
line per connected piece, with a boarding point every 200 m because the draft has
no stop lists yet. Also prints the problems to fix in QGIS. The GeoPackage is only
read, never changed. Standard library only.

Usage: python3 scripts/build_draft_network.py [planning.gpkg] [output.json]
"""
import heapq
import json
import math
import sqlite3
import struct
import sys
from collections import defaultdict
from pathlib import Path

TRANSPORT = Path(__file__).resolve().parent.parent / "transport"
JOIN_KM = 0.1
STOP_SPACING_KM = 0.2
MIN_PIECE_KM = 1.5
INTERCHANGE_KM = 0.05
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


def build_graph(lines):
    graph = defaultdict(dict)
    node = lambda v: (round(v[0], 6), round(v[1], 6))

    def link(a, b, km):
        if a != b:
            graph[a][b] = graph[b][a] = min(km, graph[a].get(b, math.inf))

    for line in lines:
        for a, b in zip(line, line[1:]):
            link(node(a), node(b), dist(a, b))
    for i, line in enumerate(lines):
        for end in (line[0], line[-1]):
            for j, other in enumerate(lines):
                if i == j:
                    continue
                gap, a, b = min((dist_to_segment(end, a, b), a, b) for a, b in zip(other, other[1:]))
                if gap <= JOIN_KM:
                    nearest = min((a, b), key=lambda v: dist(end, v))
                    link(node(end), node(nearest), dist(end, nearest))
    return graph


def shortest(graph, start):
    km, previous, queue = {start: 0}, {}, [(0, start)]
    while queue:
        d, u = heapq.heappop(queue)
        if d > km[u]:
            continue
        for v, w in graph[u].items():
            if d + w < km.get(v, math.inf):
                km[v], previous[v] = d + w, u
                heapq.heappush(queue, (d + w, v))
    return km, previous


def main_paths(graph):
    """End-to-end path of each connected piece, longest first."""
    left, paths = set(graph), []
    while left:
        km, _ = shortest(graph, min(left))
        left -= set(km)
        start = max(km, key=km.get)
        km, previous = shortest(graph, start)
        path = [max(km, key=km.get)]
        while path[-1] != start:
            path.append(previous[path[-1]])
        paths.append((km[path[0]], path))
    return sorted(paths, reverse=True)


def boarding_points(path):
    cumulative = [0.0]
    for a, b in zip(path, path[1:]):
        cumulative.append(cumulative[-1] + dist(a, b))
    count, points, i = max(1, round(cumulative[-1] / STOP_SPACING_KM)), [], 0
    for n in range(count + 1):
        km = cumulative[-1] * n / count
        while i < len(path) - 2 and cumulative[i + 1] < km:
            i += 1
        step = cumulative[i + 1] - cumulative[i]
        t = (km - cumulative[i]) / step if step else 0
        a, b = path[i], path[i + 1]
        points.append([round(km, 4), round(a[0] + t * (b[0] - a[0]), 6), round(a[1] + t * (b[1] - a[1]), 6)])
    return points


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else TRANSPORT / "lusaka_transit_planning.gpkg"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else TRANSPORT / "draft_network.json"
    if not source.exists():
        sys.exit(f"Not found: {source}")

    db = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    names = {str(i): n for i, n in db.execute("SELECT route_id, route_name FROM routes")}
    lines, empty = defaultdict(list), defaultdict(int)
    for route, blob in db.execute("SELECT route, geom FROM route_working_segments"):
        if blob is None:
            empty[str(route)] += 1
        else:
            lines[str(route)] += [l for l in parse_geometry(blob) if len(l) > 1]
    interchanges = [parse_geometry(g) for (g,) in db.execute("SELECT geom FROM interchanges WHERE geom IS NOT NULL")]
    db.close()

    print("To fix in QGIS:")
    for route in sorted(names.keys() - lines.keys(), key=int):
        print(f"  route {route} ({names[route]}): no segments")
    for route, count in empty.items():
        print(f"  route {route} ({names.get(route)}): {count} segment(s) without geometry")

    pieces = []
    for route in sorted(lines, key=int):
        paths = main_paths(build_graph(lines[route]))
        if len(paths) > 1:
            print(f"  route {route} ({names.get(route)}): {len(paths)} disconnected pieces, "
                  + ", ".join(f"{km:.1f} km" for km, _ in paths))
        for n, (km, path) in enumerate(paths, 1):
            if km >= MIN_PIECE_KM:
                pieces.append({"id": f"{route}.{n}", "name": names.get(route, f"Route {route}"),
                               "km": round(km, 4), "points": boarding_points(path)})

    served = [sum(any(dist_to_segment(p, a, b) <= INTERCHANGE_KM for l in ls for a, b in zip(l, l[1:]))
                  for ls in lines.values()) for p in interchanges]
    print(f"  interchanges within 50 m of no route: {served.count(0)}, of only one: {served.count(1)}, of {len(served)}")

    target.write_text(json.dumps(pieces, separators=(",", ":")) + "\n")
    print(f"Wrote {target} ({len(pieces)} lines)")


if __name__ == "__main__":
    main()
