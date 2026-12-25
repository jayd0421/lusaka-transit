# Project Progress

What this project is for, what has been done, what was learned, and what comes next.
Update it at the end of each working session: tick off steps, add a line to the log, and
replace the results table when the comparison changes.

**Last updated:** 25 December 2026

## Goal

Most bus trips across Lusaka have to go through the Central Business District (CBD), even when
neither end is there. This project shows **what is and what could be**: today's network next to a
proposed one, on the same trips.

- **Commuters** should see what a trip takes today and what it could take.
- **Planners** should see the evidence, the assumptions and the trade-offs.

The two networks are kept separate and compared side by side.

## Status

| Stage | Status |
| --- | --- |
| 1. Understand and map today's network | Done |
| 2. Route finder for today's network | Done, live |
| 3. Measure how much today's network depends on the CBD | Done, first version |
| 4. Draft the proposed network in QGIS | **In progress** |
| 5. Compare both networks fairly | Tools ready, waiting for the draft |
| 6. Add a "Today / Proposed" switch to the app | Not started |
| 7. Publish a story map | Not started |

## What we know so far

### Today's network

Measured on 2,000 random trips of at least 3 km, with both ends more than 1.5 km from Kulima Tower:

- 61 of 68 routes enter the CBD.
- 80% of the trips that have a route pass through the CBD.
- 94% of them need at least one transfer.
- 14% have no route within two transfers.

### What the research says

- **Transport for Cairo and WRI, *Final Report* (mapping done in 2023):** the radial network is "highly
  inefficient" and a main contributor to CBD congestion. It recommends direct services between
  townships, chosen from passenger travel data. Its example trips include Mutendere to Kabanana and
  Kanyama to Chilenje South.
- **Lusaka Public Transport Improvement Study (PPIAF):** passengers report waiting 30 minutes to over
  an hour for buses to fill outside the peak, and paying twice when they change buses.
- **ZIPAR Policy Brief No. 10 (2013):** recommends matching buses to demand, larger buses, and a
  common ticket with free transfers.
- **Lusaka City Council post (23 December 2026):** the Public Passenger Transport Co-operative proposed
  a ring route system to the Mayor, so that commuters can avoid the CBD.

### The draft network

First results, 25 December 2026, on the same trips with the same number of buses and average speed:

| Cross-town trips | Today | Draft |
| --- | --- | --- |
| No route within two transfers | 14% | 64% |
| Pass through the CBD (of trips with a route) | 80% | 31% |
| Median time where both have a route | 46 min | 48 min |

**This is an unfinished draft, not a verdict on the idea.** Lines are still disconnected and 61% of
the stops on draft routes are assumed. It already moves trips out of the CBD, but it does not connect
well enough yet.

Moving 5% of buses to three long ring-style routes, and keeping everything else as it is today, only
lowered trips through the CBD from 80% to 77%. Rings need good connections to the main roads into town.

## Next steps

### Draft network (QGIS)

- [x] Make SOS - Cosmopolitan route 2 and Waterfalls Chelstone - Airport route 22
- [ ] Name every route in the `line` field of `route_working_segments`
- [ ] Join the disconnected routes: 7, 10, 15, 16, 17, 18, 26 and 31
- [ ] Check the roads left out of routes 16, 26 and 32 (3 to 4 km each)
- [ ] Draw route 35 (Leopards Hill Cemetery)
- [ ] Redraw or delete the three segments without geometry (two on route 1, one on route 13)
- [ ] Make every interchange join at least two routes
- [ ] Add stops where the script had to assume them
- [ ] Decide on headways, fares and vehicle types, and add them as fields on the segments

After each session, run `build_draft_network.py` for the current list of problems, then
`compare_networks.js` to see what changed.

### Comparison

- [ ] Make waiting times realistic: buses that wait to fill up, by time of day
- [ ] Take vehicle size into account, not only the number of buses
- [ ] Show who loses as well as who gains, especially on direct trips into the CBD
- [ ] Add a free-transfer fare scenario
- [ ] Weight trips by population or real travel data instead of random pairs

### App and story

- [ ] Add the "Today / Proposed" switch, with a simple view for commuters and a detailed one for planners
- [ ] Build the story map, ending with "try your own trip"
- [ ] Choose a licence for the code and check the licence of the source data

## Known limits

- **Trips are random pairs of stops**, not real demand. They describe the shape of the network, not
  how many people are affected.
- **Travel times are optimistic.** Waiting is assumed to be half the time between buses.
- **The timetable covers 08:00 to 18:00 only**, and its calendar ended in December 2024. Fares and
  times may be out of date.
- **All draft routes use today's average speed** (17 km/h) and, until headways are planned, an equal
  share of the buses.

## Decisions

| Decision | Why |
| --- | --- |
| Use every stop within 5 m of a route, not only those listed in the GTFS feed | The feed skips stops on the line, such as City Market on some City Market routes |
| Rank trips by estimated time, with penalties for walking and transfers | Fewest transfers first gave some very long detours |
| Try two transfers only when nothing simpler exists | Each extra bus costs another fare |
| Give both networks the same number of buses unless headways are planned | More buses make any network look better |
| Keep the planning GeoPackage's structure and convert it with a script | It suits planning work, and nothing has to be entered twice |
| Keep all route information in `route_working_segments` | One table is quicker to edit and cannot disagree with another |
| Treat `transit_stops` as the full stop list once today's stops are copied into it | Stops can be moved or deleted in one table, and none is counted twice |
| Take the direction of travel from OpenStreetMap's one-way roads | No need to tag directions by hand |
| Keep `transport/` and `docs/` out of Git for now | Draft data and other people's publications |

## Log

| Date | Progress |
| --- | --- |
| 22 November 2026 | First version of the route finder, with README and live demo |
| 24 November 2026 | Isochrone maps and movement animation; fares and expandable trip details |
| 25 November 2026 | Hover tooltips, picker for overlapping routes, better scrolling on phones |
| 25 December 2026 | Fixed map clicks; travel times, two transfers and clearer messages; routing moved to its own file with tests |
| 25 December 2026 | Read the background studies; measured CBD dependence; first comparison with the draft network |
| 25 December 2026 | Draft routes built in both directions with matched stops, and checked against today's routes (92% of matched stops agree on direction) |
