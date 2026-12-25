# Lusaka Public Transport Route Finder

An interactive, client-side web map and transit route planner for Lusaka, Zambia. Built with **MapLibre GL JS**, **OpenFreeMap**, and **Turf.js**, it allows commuters and urban planners to explore informal and formal bus corridors, inspect stops, and compute itineraries with up to 2 transfers directly in the browser—with zero backend servers or API tokens required.

It is the first part of a larger project: comparing Lusaka's current network, where most cross-town trips go through the city centre, with a proposed one that connects neighbourhoods more directly. See [PROGRESS.md](PROGRESS.md) for the goal, findings so far and next steps.

🔗 **Live Demo:** [https://jayd0421.github.io/lusaka-transit/](https://jayd0421.github.io/lusaka-transit/)

[![Lusaka Public Transport Route Finder Preview](assets/preview.jpeg)](https://jayd0421.github.io/lusaka-transit/)

---

## Features

- **Direct & Multi-Leg Transit Routing:** Finds direct and 1-transfer journeys across 136 directional corridors and 793 stops, trying 2 transfers when nothing simpler exists.
- **Estimated Travel Times:** Ranks trips by time (walking, average wait and ride) using GTFS stop times and headways for the current time of day, with penalties for walking and transfers.
- **Direction-Aware Stops:** Each direction of a route has its own ordered list of stops, taken from the GTFS feed plus any stop within 5m of the route line.
- **Multiple Input Methods:**
  - Click anywhere on the map to drop **Origin (A)** and **Destination (B)** pins.
  - Type to search and autocomplete from all mapped Lusaka bus stops.
  - Use **Live GPS Geolocation** (<img src="assets/location-crosshairs.svg" width="14" height="14" alt="Location Crosshairs" />) to route from your current position.
  - One-click **Swap (`⇅`)** button to reverse origin and destination for return trips.
- **Interactive Map Inspection:**
  - Hover over any bus stop to preview its name, or click it to view all routes serving that stop and set it as your destination with a **"Go here"** button.
  - Hover over any route line to see all route names along that corridor, or click it to highlight the full directional route (with a picker when multiple routes overlap) and inspect vehicle type, fare (ZMW), and route length.
  - Displays dashed walking connectors (`Origin → Boarding Stop`, `Transfer Walk`, and `Alighting Stop → Destination`) alongside color-coded boarding, transfer, and alighting stop markers.
- **Responsive Mobile Layout:** Automatically adapts into a collapsible bottom sheet on mobile screens.

---

## Tech Stack

- **Map Rendering:** [MapLibre GL JS](https://maplibre.org)
- **Vector Basemap:** [OpenFreeMap](https://openfreemap.org) (`Liberty` style)
- **Client-Side Spatial Analysis:** [Turf.js](https://turfjs.org)
- **Data Preparation:** Python 3 (standard library only), with [QGIS](https://qgis.org) for the proposed network
- **Frontend:** Vanilla HTML5, CSS3, and JavaScript (ES6+) — zero build step

---

## Project Structure

```text
lusaka-transit/
├── index.html                        # App layout, autocomplete datalist, and UI controls
├── style.css                         # Desktop sidebar, mobile bottom-sheet, and popup styles
├── app.js                            # MapLibre setup, inputs, result cards, and popups
├── routing.js                        # Routing engine (no map or DOM code)
├── README.md                         # Project documentation
├── PROGRESS.md                       # Goal, findings, next steps and decisions
├── assets/                           # Preview image and icons
├── analysis/
│   ├── animations.ipynb              # GTFS + MovingPandas + Kepler.gl trajectory animation
│   ├── quantitative.ipynb            # r5py travel-time matrix and isochrone maps
│   ├── map1_isochrone_polygons.png   # Filled travel-time isochrone bands
│   └── map2_street_travel_times.png  # Street-level transit reachability map
├── scripts/
│   ├── build_route_index.py          # Rebuilds data/route_index.json from the GTFS feed
│   ├── build_draft_network.py        # Builds draft routes and matches stops, both directions
│   └── compare_networks.js           # Compares today's network with the draft
├── tests/
│   ├── routing.test.js               # Routing engine tests
│   └── test_draft_network.py         # Draft route and stop matching tests
└── data/
    ├── gtfs.zip                      # Lusaka GTFS feed
    ├── lusaka.osm.pbf                # OpenStreetMap extract for r5py routing
    ├── route_index.json              # Generated: ordered stops, travel times and headways
    ├── processed_trips.geojson       # Cleaned directional bus route itineraries
    └── processed_stops.geojson       # Digitized bus stop locations
```

---

## Running Locally

Because modern browsers restrict `fetch()` requests to local GeoJSON files over the `file://` protocol, serve the folder using any local HTTP server:

```bash
# Using Python 3
python -m http.server 8000
```

Then open [http://localhost:8000](http://localhost:8000) in your browser.

After changing the GTFS feed or either GeoJSON file, rebuild the route index:

```bash
python3 scripts/build_route_index.py
```

Run the tests (needs Node 18+):

```bash
node --test tests/*.test.js
python3 -m unittest discover tests
```

---

## Comparing with the Proposed Network

The proposed network is drawn in QGIS, in `transport/lusaka_transit_planning.gpkg`. That folder is not in this repository yet, so these commands only work with a local copy:

```bash
python3 scripts/build_draft_network.py
node scripts/compare_networks.js
```

The first command builds each draft route in both directions, matches stops to it and lists problems to fix. The second runs the same trips on both networks. The draft is unfinished, so read its results with the limits in [PROGRESS.md](PROGRESS.md) in mind.

The first command also writes `draft_routes.geojson` and `draft_stops.geojson` next to the GeoPackage. Open them in QGIS to check the matching: style stops by `source` (`today`, `new`, `interchange` or `assumed`) and routes by `direction` (`outbound`, `inbound` or `unused`).

---

## Limitations

- Travel times are estimates. Waiting is assumed to be half the time between buses, but many minibuses wait until they are full.
- The GTFS feed covers 08:00 to 18:00 and its calendar ended in December 2024. Other hours use the nearest period, and fares may have changed.
- Walking distances are straight lines.

---

## Data Source & Credits

- **Transit Dataset:** [Digital Transport for Africa — Lusaka Public Transport Data](https://gitlab.com/digitaltransport/data/africa/lusaka)
- **Basemap Data:** © [OpenStreetMap](https://openstreetmap.org) contributors, rendered via [OpenFreeMap](https://openfreemap.org)
- **Author:** Created by [Jedidiah Chibinga](https://jedidiahchibinga.wixsite.com/jedidiah-chibinga) — Earth Observation & Geospatial Data Scientist
