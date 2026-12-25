// Compare today's network with the draft on the same trips.
// Usage: node scripts/compare_networks.js [draft_network.json]
//
// Both networks get the same number of buses and the same average speed, so a
// difference comes from the routes themselves. Trips are random pairs of today's
// stops, not real demand. Waiting is half the headway, which is optimistic for
// minibuses that wait to fill up.
const fs = require('node:fs');
const path = require('node:path');
const R = require('../routing.js');

const TRIPS = 2000;
const MIN_TRIP_KM = 3;
const CBD_RADIUS_KM = 1.5; // around Kulima Tower
const PERIOD = 0;          // morning, 08:00-11:00

const root = path.join(__dirname, '..');
const load = f => JSON.parse(fs.readFileSync(f, 'utf8'));
const data = f => load(path.join(root, 'data', f));
const draftFile = process.argv[2] || path.join(root, 'transport', 'draft_network.json');
if (!fs.existsSync(draftFile)) {
  console.error(`Not found: ${draftFile}\nRun python3 scripts/build_draft_network.py first.`);
  process.exit(1);
}

const today = R.buildNetwork(data('processed_trips.geojson'), data('processed_stops.geojson'), data('route_index.json'));

// Buses on the road and average speed implied by today's timetable
let buses = 0, km = 0, minutes = 0;
for (const r of today.routes) {
  const duration = r.minutes[PERIOD].at(-1);
  buses += duration / r.headways[PERIOD];
  km += r.stops.at(-1).locationKm - r.stops[0].locationKm;
  minutes += duration;
}
const kmPerMin = km / minutes;

function buildDraft(lines) {
  const headway = lines.reduce((sum, l) => sum + 2 * l.km / kmPerMin, 0) / buses;
  const trips = [], stops = [], routes = {};
  for (const line of lines) {
    const points = line.points.map(([at, ...coordinates]) => {
      const gid = stops.length + 1;
      stops.push({ properties: { gid, name: line.name }, geometry: { type: 'Point', coordinates } });
      return { gid, at };
    });
    const back = points.map(p => ({ gid: p.gid, at: line.km - p.at })).reverse();
    [points, back].forEach((stopsInOrder, direction) => {
      const gid = `${line.id}.${direction}`;
      trips.push({ properties: { gid, route_long: line.name } });
      const times = stopsInOrder.map(p => p.at / kmPerMin);
      routes[gid] = {
        stops: stopsInOrder.map(p => p.gid),
        km: stopsInOrder.map(p => p.at),
        minutes: [times, times, times],
        headways: [headway, headway, headway]
      };
    });
  }
  return { headway, net: R.buildNetwork({ features: trips }, { features: stops }, { routes }) };
}

const draft = buildDraft(load(draftFile));
const hub = today.stops.find(s => s.name.startsWith('Kulima Tower - Ben Bella')).coord;
const inCbd = coord => R.distanceKm(coord, hub) <= CBD_RADIUS_KM;
const best = (net, from, to) => R.findItineraries(net, from, to, PERIOD).itineraries[0];
const viaCbd = trip => trip.legs.some(l => l.stops.some(s => inCbd(s.coord)));
const median = list => [...list].sort((a, b) => a - b)[list.length >> 1];
const percent = (n, of) => of ? `${Math.round(100 * n / of)}%` : 'n/a';

function compare(title, accept) {
  let seed = 11; // fixed, so runs are repeatable
  const random = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
  const pick = () => today.stops[Math.floor(random() * today.stops.length)].coord;
  const results = [];
  while (results.length < TRIPS) {
    const from = pick(), to = pick();
    if (R.distanceKm(from, to) < MIN_TRIP_KM || !accept(from, to)) continue;
    results.push([best(today, from, to), best(draft.net, from, to)]);
  }
  const both = results.filter(([a, b]) => a && b);
  const column = i => {
    const found = results.map(r => r[i]).filter(Boolean);
    return {
      'No route': percent(TRIPS - found.length, TRIPS),
      'Through the CBD': percent(found.filter(viaCbd).length, found.length),
      'Direct': percent(found.filter(t => !t.transfers).length, found.length),
      'Median minutes (where both work)': both.length ? Math.round(median(both.map(r => r[i].minutes))) : 'n/a'
    };
  };
  console.log(`\n${title}`);
  console.table({ Today: column(0), Draft: column(1) });
}

console.log(`${Math.round(buses)} buses at ${(kmPerMin * 60).toFixed(1)} km/h; draft headway ${draft.headway.toFixed(1)} min on every line`);
compare('Cross-town trips (neither end in the CBD)', (a, b) => !inCbd(a) && !inCbd(b));
const covered = new Map(today.stops.map(s =>
  [s.coord, draft.net.stops.some(d => R.distanceKm(d.coord, s.coord) <= R.MAX_WALK_KM)]));
compare('Cross-town trips the draft reaches at both ends', (a, b) =>
  !inCbd(a) && !inCbd(b) && covered.get(a) && covered.get(b));
compare('Trips into the CBD', (a, b) => !inCbd(a) && inCbd(b));

// Township pairs the 2023 WRI / Transport for Cairo study used to show the CBD detour
console.log('\nNamed trips');
const place = name => (today.stops.find(s => s.name.trim() === name) ||
  today.stops.find(s => s.name.startsWith(name)) || today.stops.find(s => s.name.includes(name)));
const describe = t => t
  ? `${Math.round(t.minutes)} min, ${t.transfers} transfer(s)${viaCbd(t) ? ', via CBD' : ''}` : 'no route';
const rows = {};
for (const [a, b] of [['Mutendere', 'Kabanana'], ['Kanyama', 'Chilenje'], ['Kanyama', 'Mutendere']]) {
  const from = place(a), to = place(b);
  if (!from || !to) { console.log(`  ${a} - ${b}: stop not found`); continue; }
  rows[`${from.name.trim()} - ${to.name.trim()}`] = {
    Today: describe(best(today, from.coord, to.coord)),
    Draft: describe(best(draft.net, from.coord, to.coord))
  };
}
console.table(rows);
