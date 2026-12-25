// Routing engine: no map or DOM code, so it also runs in Node (see tests/).
(function (root) {
  const MAX_WALK_KM = 0.8;      // to the first stop and from the last one
  const MAX_TRANSFER_KM = 0.2;  // between two buses
  const WALK_MIN_PER_KM = 60 / 4.5;
  const WALK_WEIGHT = 2;        // a minute walking counts as two when ranking
  const TRANSFER_PENALTY = 10;  // minutes added per transfer when ranking (extra fare and hassle)
  const MAX_RESULTS = 8;

  const walkCost = km => km * WALK_MIN_PER_KM * WALK_WEIGHT;

  function distanceKm(a, b) {
    const rad = Math.PI / 180;
    const x = Math.sin((b[1] - a[1]) * rad / 2) ** 2 +
      Math.cos(a[1] * rad) * Math.cos(b[1] * rad) * Math.sin((b[0] - a[0]) * rad / 2) ** 2;
    return 2 * 6371.0088 * Math.asin(Math.sqrt(x));
  }

  // Join routes, stops and the prebuilt index (scripts/build_route_index.py)
  function buildNetwork(tripsData, stopsData, routeIndex) {
    const stops = stopsData.features.map(f => ({
      gid: f.properties.gid,
      name: f.properties.name,
      coord: f.geometry.coordinates
    }));
    const idByGid = new Map(stops.map((s, id) => [s.gid, id]));

    const routes = tripsData.features.map(trip => {
      const info = routeIndex.routes[trip.properties.gid];
      const stopIds = info.stops.map(gid => idByGid.get(gid));
      return {
        trip,
        stopIds,
        stops: stopIds.map((id, i) => ({ ...stops[id], locationKm: info.km[i] })),
        minutes: info.minutes,
        headways: info.headways
      };
    });

    const nearby = stops.map((a, i) => {
      const list = [];
      stops.forEach((b, j) => {
        if (Math.abs(a.coord[1] - b.coord[1]) > 0.002) return; // ~220m, skips most pairs cheaply
        const km = i === j ? 0 : distanceKm(a.coord, b.coord);
        if (km <= MAX_TRANSFER_KM) list.push({ id: j, km });
      });
      return list;
    });

    return { stops, routes, nearby };
  }

  // GTFS periods start at 08:00, 11:00 and 15:00. Earlier and later hours use the closest one.
  function periodFor(date) {
    const hour = (date.getUTCHours() + 2) % 24; // Lusaka is UTC+2 all year
    return hour < 11 ? 0 : hour < 15 ? 1 : 2;
  }

  function stopsWithinWalk(net, point) {
    const found = new Map();
    net.stops.forEach((s, id) => {
      const km = distanceKm(point, s.coord);
      if (km <= MAX_WALK_KM) found.set(id, km);
    });
    return found;
  }

  // Cheapest way to reach every stop on a route, given the cost of standing at each stop
  function ride(route, standing, period) {
    const minutes = route.minutes[period];
    const wait = route.headways[period] / 2;
    const cost = [];
    const boardAt = [];
    let best = Infinity;
    let bestBoard = -1;
    route.stopIds.forEach((id, i) => {
      cost.push(best + minutes[i]);
      boardAt.push(bestBoard);
      const here = standing[id] + wait - minutes[i];
      if (here < best) {
        best = here;
        bestBoard = i;
      }
    });
    return { route, cost, boardAt, from: null };
  }

  function emptyStanding(net) {
    return { cost: new Float64Array(net.stops.length).fill(Infinity), from: [] };
  }

  // Get off the bus anywhere along a ride and walk to nearby stops
  function addTransfers(net, leg, standing) {
    leg.route.stopIds.forEach((id, i) => {
      if (leg.cost[i] === Infinity) return;
      for (const n of net.nearby[id]) {
        const cost = leg.cost[i] + walkCost(n.km) + TRANSFER_PENALTY;
        if (cost < standing.cost[n.id]) {
          standing.cost[n.id] = cost;
          standing.from[n.id] = { leg, alightAt: i, walkKm: n.km };
        }
      }
    });
  }

  function bestFinish(leg, egress) {
    let best = null;
    leg.route.stopIds.forEach((id, i) => {
      if (!egress.has(id) || leg.cost[i] === Infinity) return;
      const cost = leg.cost[i] + walkCost(egress.get(id));
      if (!best || cost < best.cost) best = { leg, alightAt: i, cost };
    });
    return best;
  }

  function toItinerary(finish, access, egress, period) {
    const legs = [];
    const transferWalksKm = [];
    let { leg, alightAt } = finish;
    const alightWalkKm = egress.get(leg.route.stopIds[alightAt]);
    let boardWalkKm;
    for (;;) {
      const { route } = leg;
      const boardAt = leg.boardAt[alightAt];
      legs.unshift({
        trip: route.trip,
        stops: route.stops.slice(boardAt, alightAt + 1),
        minutes: route.headways[period] / 2 + route.minutes[period][alightAt] - route.minutes[period][boardAt]
      });
      const boardId = route.stopIds[boardAt];
      if (!leg.from) {
        boardWalkKm = access.get(boardId);
        break;
      }
      const link = leg.from[boardId];
      transferWalksKm.unshift(link.walkKm);
      leg = link.leg;
      alightAt = link.alightAt;
    }
    const walkKm = boardWalkKm + alightWalkKm + transferWalksKm.reduce((a, b) => a + b, 0);
    return {
      cost: finish.cost,
      transfers: legs.length - 1,
      minutes: walkKm * WALK_MIN_PER_KM + legs.reduce((sum, l) => sum + l.minutes, 0),
      fare: legs.reduce((sum, l) => sum + (l.trip.properties.fare || 0), 0),
      walkKm, boardWalkKm, transferWalksKm, alightWalkKm, legs
    };
  }

  /**
   * Best itinerary for each pair of first and last route, ranked by estimated time
   * plus penalties for walking and transfers. Two transfers are only tried when
   * nothing simpler exists. When nothing is found, `reason` is 'origin' or
   * 'destination' (no stop within walking distance) or 'connection'.
   */
  function findItineraries(net, origin, destination, period) {
    const access = stopsWithinWalk(net, origin);
    if (!access.size) return { itineraries: [], reason: 'origin' };
    const egress = stopsWithinWalk(net, destination);
    if (!egress.size) return { itineraries: [], reason: 'destination' };

    const start = emptyStanding(net);
    for (const [id, km] of access) start.cost[id] = walkCost(km);

    const finishes = [];
    const finish = leg => {
      const f = bestFinish(leg, egress);
      if (f) finishes.push(f);
    };
    // Ride every other route from where `standing` leaves us
    const rideOn = (standing, skip) => {
      const legs = [];
      for (const route of net.routes) {
        if (route === skip) continue;
        const leg = ride(route, standing.cost, period);
        if (leg.boardAt[leg.boardAt.length - 1] === -1) continue;
        leg.from = standing.from;
        finish(leg);
        legs.push(leg);
      }
      return legs;
    };

    const secondLegs = [];
    for (const route of net.routes) {
      const first = ride(route, start.cost, period);
      if (first.boardAt[first.boardAt.length - 1] === -1) continue;
      finish(first);
      const standing = emptyStanding(net);
      addTransfers(net, first, standing);
      secondLegs.push({ route, legs: rideOn(standing, route) });
    }

    if (!finishes.length) {
      for (const { route, legs } of secondLegs) {
        const standing = emptyStanding(net);
        for (const leg of legs) addTransfers(net, leg, standing);
        rideOn(standing, route);
      }
    }
    if (!finishes.length) return { itineraries: [], reason: 'connection' };

    finishes.sort((a, b) => a.cost - b.cost);
    const seen = new Set();
    const itineraries = [];
    for (const f of finishes) {
      if (f.cost > finishes[0].cost * 2) break; // much worse than the best option
      const item = toItinerary(f, access, egress, period);
      const key = item.legs.map(l =>
        [l.trip.properties.route_long, l.stops[0].name, l.stops[l.stops.length - 1].name].join('|')
      ).join('->');
      if (seen.has(key)) continue;
      seen.add(key);
      itineraries.push(item);
      if (itineraries.length === MAX_RESULTS) break;
    }
    return { itineraries, reason: null };
  }

  const api = { buildNetwork, findItineraries, periodFor, distanceKm, MAX_WALK_KM, MAX_TRANSFER_KM };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.TransitRouting = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
