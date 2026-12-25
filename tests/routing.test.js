// Run with: node --test tests/*.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const R = require('../routing.js');

const load = f => JSON.parse(fs.readFileSync(path.join(__dirname, '../data', f), 'utf8'));
const net = R.buildNetwork(load('processed_trips.geojson'), load('processed_stops.geojson'), load('route_index.json'));

// Fixed pseudo-random stop pairs at least 1.5 km apart
let seed = 7;
const random = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
const pairs = [];
while (pairs.length < 300) {
  const pick = () => net.stops[Math.floor(random() * net.stops.length)].coord;
  const pair = [pick(), pick()];
  if (R.distanceKm(...pair) >= 1.5) pairs.push(pair);
}

test('every route has stops in order with increasing times', () => {
  assert.equal(net.routes.length, 136);
  for (const r of net.routes) {
    const last = r.stops[r.stops.length - 1];
    assert.ok(last.locationKm <= r.trip.properties.len_km * 1.01);
    for (let i = 1; i < r.stops.length; i++) {
      assert.ok(r.stops[i].locationKm > r.stops[i - 1].locationKm);
      for (const m of r.minutes) assert.ok(m[i] >= m[i - 1]);
    }
  }
});

test('riding a route end to end offers that route directly', () => {
  for (const r of net.routes) {
    const ends = [r.stops[0].coord, r.stops[r.stops.length - 1].coord];
    if (R.distanceKm(...ends) < 1.5) continue;
    const { itineraries } = R.findItineraries(net, ...ends, 0);
    assert.ok(itineraries.some(i => i.transfers === 0), r.trip.properties.trip_short);
  }
});

test('itineraries are connected, consistent and ranked', () => {
  for (const [o, d] of pairs) {
    const { itineraries, reason } = R.findItineraries(net, o, d, 1);
    if (!itineraries.length) { assert.equal(reason, 'connection'); continue; }
    itineraries.forEach((it, n) => {
      if (n) assert.ok(it.cost >= itineraries[n - 1].cost);
      assert.ok(it.transfers <= 2 && it.minutes > 0);
      assert.equal(it.transferWalksKm.length, it.transfers);
      const at = (leg, i) => leg.stops.at(i).coord;
      const near = (a, b, km) => assert.ok(Math.abs(R.distanceKm(a, b) - km) < 1e-9);
      near(o, at(it.legs[0], 0), it.boardWalkKm);
      near(at(it.legs.at(-1), -1), d, it.alightWalkKm);
      it.legs.forEach((leg, i) => {
        assert.ok(leg.stops.length >= 2);
        if (i) near(at(it.legs[i - 1], -1), at(leg, 0), it.transferWalksKm[i - 1]);
      });
      assert.ok(Math.max(it.boardWalkKm, it.alightWalkKm) <= R.MAX_WALK_KM);
      assert.ok(it.transferWalksKm.every(km => km <= R.MAX_TRANSFER_KM));
    });
  }
});

test('reports which end has no stop nearby', () => {
  const stop = net.stops[0].coord;
  const farAway = [27, -14];
  assert.equal(R.findItineraries(net, farAway, stop, 0).reason, 'origin');
  assert.equal(R.findItineraries(net, stop, farAway, 0).reason, 'destination');
});

test('picks the time period from Lusaka time (UTC+2)', () => {
  const at = h => R.periodFor(new Date(Date.UTC(2026, 0, 1, h)));
  assert.deepEqual([at(4), at(6), at(9), at(12), at(13), at(20)], [0, 0, 1, 1, 2, 2]);
});
