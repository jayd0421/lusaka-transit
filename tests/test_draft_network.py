# Run with: python3 -m unittest discover tests
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_draft_network as B

LAT, LON = -15.4, 28.3
at = lambda east_m, north_m: (LON + east_m / 1000 / B.KX, LAT + north_m / 1000 / B.KM_PER_DEG)
stop = lambda name, east, north, source="today", direction=None: {
    "id": name, "name": name, "source": source, "direction": direction, "coord": at(east, north)}
# Going east, the left side is north, so the eastbound carriageway is the northern one
EASTBOUND = [at(0, 20), at(1000, 20), at(2000, 20)]
WESTBOUND = [at(2000, 0), at(1000, 0), at(0, 0)]


def route(segments, start=at(0, 10), end=at(2000, 10)):
    out = {}
    for travel, (a, b) in {"outbound": (start, end), "inbound": (end, start)}.items():
        graph = B.build_graph(segments, travel)
        out[travel] = B.find_path(graph, set(graph), a, b)
    return out


class DraftNetwork(unittest.TestCase):
    def test_each_direction_uses_its_own_carriageway(self):
        paths = route([(EASTBOUND, "F", None), (WESTBOUND, "F", None)])
        self.assertEqual({p[1] for p in map(B.node, EASTBOUND)}, {p[1] for p in paths["outbound"][0]})
        self.assertEqual({p[1] for p in map(B.node, WESTBOUND)}, {p[1] for p in paths["inbound"][0]})
        self.assertEqual([paths[t][1]["wrong way"] for t in paths], [0, 0])

    def test_stops_go_to_the_matching_direction_in_order(self):
        paths = route([(EASTBOUND, "F", None), (WESTBOUND, "F", None)])
        stops = [stop("n2", 1500, 21), stop("n1", 500, 19), stop("s1", 500, 1), stop("s2", 1500, -12)]
        names = lambda t: [s["name"] for s in B.match_stops(paths[t][0], t, stops)]
        self.assertEqual(names("outbound"), ["n1", "n2"])
        self.assertEqual(names("inbound"), ["s2", "s1"])

    def test_carriageways_seven_metres_apart_keep_their_own_stops(self):
        paths = route([([at(0, 7), at(2000, 7)], "F", None), ([at(2000, 0), at(0, 0)], "F", None)])
        stops = [stop("north", 500, 7), stop("south", 1500, 0)]
        names = lambda t: [s["name"] for s in B.match_stops(paths[t][0], t, stops)]
        self.assertEqual(names("outbound"), ["north"])
        self.assertEqual(names("inbound"), ["south"])

    def test_two_way_road_shares_stops_unless_drawn_beside_it_or_marked(self):
        paths = route([([at(0, 0), at(2000, 0)], "B", None)])
        stops = [stop("centre", 400, 2), stop("north", 800, 15), stop("south", 1200, -15),
                 stop("marked", 1600, 0, "new", "inbound"), stop("far", 1000, 60)]
        names = lambda t: [s["name"] for s in B.match_stops(paths[t][0], t, stops)]
        self.assertEqual(names("outbound"), ["centre", "north"])
        self.assertEqual(names("inbound"), ["marked", "south", "centre"])

    def test_missing_carriageway_is_reported_not_dropped(self):
        paths = route([(EASTBOUND, "F", None)])
        self.assertEqual(paths["outbound"][1]["wrong way"], 0)
        self.assertAlmostEqual(paths["inbound"][1]["wrong way"], 2, places=2)

    def test_short_one_way_segments_are_not_jumped_backwards(self):
        pieces = [([at(x, 20), at(x + 50, 20)], "F", None) for x in range(0, 2000, 50)]
        off_road = route(pieces)["inbound"][1]
        self.assertGreater(off_road["wrong way"], 1.6)  # both ends may start up to 150 m in
        self.assertLess(off_road["gap"], 0.05)

    def test_side_roads_off_the_path_are_reported(self):
        main, side = [at(0, 0), at(1000, 0), at(2000, 0)], [at(1000, 0), at(1000, 600)]
        segments = [(main, "B", None), (side, "B", None)]
        paths = [p[0] for p in route(segments, at(0, 0), at(2000, 0)).values()]
        self.assertEqual(B.unused_parts(segments, paths), [side])

    def test_marked_direction_is_followed(self):
        north, south = [at(0, 100), at(2000, 100)], [at(0, 0), at(2000, 0)]
        paths = route([(north, "B", "outbound"), (south, "B", "inbound")], at(0, 50), at(2000, 50))
        self.assertEqual({p[1] for p in paths["outbound"][0]}, {B.node(north[0])[1]})
        self.assertEqual({p[1] for p in paths["inbound"][0]}, {B.node(south[0])[1]})

    def test_carriageway_names_follow_the_direction_of_travel(self):
        record = lambda fid, points, name, oneway="F": {"fid": fid, "points": points, "oneway": oneway, "name": name}
        records = [record(1, EASTBOUND, "West - East"), record(2, WESTBOUND, "east -  WEST")]
        paths = {t: p[0] for t, p in route([(EASTBOUND, "F", None), (WESTBOUND, "F", None)]).items()}
        names = B.route_names(records)
        for order in (names, names[::-1]):
            named, wrong = B.name_directions(records, paths, order)
            self.assertEqual((named["outbound"], named["inbound"], wrong), ("West - East", "east - WEST", []))

        half = [at(1000, 20), at(2000, 20)]
        records = [record(1, EASTBOUND[:2], "West - East"), record(2, WESTBOUND, "East - West"), record(3, half[:1] + [at(1200, 20)], "East - West")]
        paths = {t: p[0] for t, p in route([(EASTBOUND[:2], "F", None), ([at(1000, 20), at(1200, 20)], "F", None),
                                            ([at(1200, 20), at(2000, 20)], "F", None), (WESTBOUND, "F", None)]).items()}
        self.assertEqual(B.name_directions(records, paths, ["West - East", "East - West"])[1], [3])

    def test_one_name_is_reversed_for_the_way_back(self):
        named, _ = B.name_directions([], {}, ["SOS - Cosmopolitan"])
        self.assertEqual(named, {"outbound": "SOS - Cosmopolitan", "inbound": "Cosmopolitan - SOS"})

    def test_long_gaps_get_assumed_stops(self):
        path = [at(0, 0), at(3000, 0)]
        served = B.match_stops(path, "outbound", [stop("a", 50, 0), stop("b", 500, 0)])
        filled, longest = B.fill_gaps(path, served, "x")
        self.assertAlmostEqual(longest, 2.5, places=2)
        km = [s["km"] for s in filled]
        self.assertTrue(all(b - a <= B.ASSUMED_SPACING_KM + 0.1 for a, b in zip(km, km[1:])))
        self.assertAlmostEqual(km[-1], 3, places=2)

    def test_a_drawn_road_is_used_instead_of_jumping_a_gap(self):
        # A slip road passes 20 m from the main road but joins it 300 m further back
        slip = [at(1000, -400), at(1000, -20), at(700, -20), at(700, 0)]
        path, used, _ = route([([at(0, 0), at(700, 0), at(1000, 0)], "F", None),
                               ([at(1000, 0), at(2000, 0)], "F", None), (slip, "B", None)],
                              start=at(1000, -400), end=at(2000, 0))["outbound"]
        self.assertEqual(used["gap"], 0)
        self.assertIn(B.node(at(700, 0)), path)

    def test_a_loop_at_the_terminus_is_used_both_ways_round(self):
        # Buses arrive along the short side; the long side is one-way, back to the main road
        main = [at(0, 0), at(3000, 0)]
        short, long = [at(0, 0), at(0, 400)], [at(0, 400), at(100, 400), at(100, 0)]
        segments = [(main[:1] + [at(100, 0)] + main[1:], "B", None), (short, "B", None), (long, "F", None)]
        graphs = {t: B.build_graph(segments, t) for t in ("outbound", "inbound")}
        a, b = at(0, 400), at(3000, 0)
        both_short = B.build_graph(segments[:2], "outbound")
        paths = {"outbound": B.find_path(both_short, set(both_short), a, b),
                 "inbound": B.find_path(graphs["inbound"], set(graphs["inbound"]), b, a)}
        looped = B.use_loops(graphs, set(graphs["outbound"]), a, b, paths)
        self.assertIn(B.node(at(100, 400)), looped["outbound"][0])
        self.assertNotIn(B.node(at(100, 400)), looped["inbound"][0])

    def test_copied_stops_are_not_counted_twice(self):
        today = [stop("today-1", 0, 0), stop("today-2", 500, 0), stop("today-3", 900, 0)]
        copy = lambda s: {**s, "id": "new-" + s["id"], "source": "new"}
        mine = stop("mine", 1500, 0, "new")
        ids = lambda drawn: [s["id"] for s in B.merge_stops(today, drawn)]
        self.assertEqual(ids([mine]), ["today-1", "today-2", "today-3", "mine"])
        # Most are copied, so the third was deleted on purpose
        self.assertEqual(ids([copy(today[0]), copy(today[1]), mine]), ["today-1", "today-2", "mine"])


if __name__ == "__main__":
    unittest.main()
