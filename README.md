# Lusaka Public Transport Route Finder

An interactive, client-side web map and transit route planner for Lusaka, Zambia. Built with **MapLibre GL JS**, **OpenFreeMap**, and **Turf.js**, it allows commuters and urban planners to explore informal and formal bus corridors, inspect stops, and compute itineraries with up to 2 transfers directly in the browser—with zero backend servers or API tokens required.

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
├── assets/                           # Preview image and icons
├── analysis/
│   ├── animations.ipynb              # GTFS + MovingPandas + Kepler.gl trajectory animation
│   ├── quantitative.ipynb            # r5py travel-time matrix and isochrone maps
│   ├── map1_isochrone_polygons.png   # Filled travel-time isochrone bands
│   └── map2_street_travel_times.png  # Street-level transit reachability map
├── scripts/
│   ├── build_route_index.py          # Rebuilds data/route_index.json from the GTFS feed
│   ├── build_draft_network.py        # Reads draft routes from the planning GeoPackage
│   └── compare_networks.js           # Compares today's network with the draft
├── tests/
│   └── routing.test.js               # Routing engine tests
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

After changing the GTFS feed or either GeoJSON file, rebuild the route index. Run the tests with Node 18+:

```bash
python3 scripts/build_route_index.py
node --test tests/*.test.js
```

To compare today's network with the draft in `transport/lusaka_transit_planning.gpkg` (kept out of Git for now):

```bash
python3 scripts/build_draft_network.py
node scripts/compare_networks.js
```

---

## Data Source & Credits

- **Transit Dataset:** [Digital Transport for Africa — Lusaka Public Transport Data](https://gitlab.com/digitaltransport/data/africa/lusaka)
- **Basemap Data:** © [OpenStreetMap](https://openstreetmap.org) contributors, rendered via [OpenFreeMap](https://openfreemap.org)
- **Author:** Created by [Jedidiah Chibinga](https://jedidiahchibinga.wixsite.com/jedidiah-chibinga) — Earth Observation & Geospatial Data Scientist
