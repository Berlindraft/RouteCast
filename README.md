# RouteCast

RouteCast compares road routes using the weather a driver is expected to encounter along the way. Enter a US origin and destination, departure time, time zone, cargo weight, and checkpoint spacing. The planner combines route geometry, estimated checkpoint arrival times, hourly weather, and load-specific risk. The map compares alternatives and provides a 48-hour forecast view.

The React frontend lives here. The planner API is registered in the sibling `bakend3` FastAPI service as `POST /api/routecast/plan`. It uses the shared `X-App-ID` header, errors, CORS, rate limit, and container. The account-free route follows the existing public form pattern. There are no new backend environment variables or databases. This integration uses the shared FastAPI stack even though the assessment brief specifies Django.

## Run locally

Start the shared backend from `pyvi/bakend3` using its existing local configuration.

```powershell
.\.venv\Scripts\python.exe -m cli.server.main
```

Start the frontend from `pyvi/RouteCast/frontend`.

```powershell
npm ci
npm run dev
```

Open [RouteCast on Vite](http://localhost:5173/). The development proxy reads the backend's existing `PORT`, defaulting to 8080. The opening Denver–Salt Lake City example uses real OSRM routes and simulated weather so the interface is usable while providers are unavailable. Select **Compare routes** for live forecasts.

## Planning model

- OSRM returns standard driving routes and segment durations. The planner seeks up to three genuinely different routes and reports fewer when alternatives cannot be found. It does not certify truck clearance, road closures, or gross vehicle weight restrictions.
- RouteCast checks every 10, 25, or 50 miles and includes both endpoints. Scoring uses the closest hourly forecast to each checkpoint ETA. Each interval takes its endpoints' higher risk. Missing readings are marked unknown and exclude that route from a recommendation.
- Routes with No Travel miles are excluded. Remaining routes are ranked by Severe miles, High miles, distance-weighted average risk, and travel time, in that order. Wind escalation follows the supplied cargo-weight thresholds. At shared rain and snow cutoffs, the higher category applies, except for the brief's explicit upper bounds of 1 in/hr rain and 3 in/hr snow.
- The heatmap displays estimated weather risk at a selected forecast hour from departure through hour 48. Route summaries use each checkpoint's own ETA. Dragging the slider redraws existing data locally.

## Deploy

Deploy the new router with the existing `bakend3` Render service. The frontend can use the included Vercel rewrite from `/api/routecast/plan` to the existing Render host. Set the frontend root to `frontend`, the build command to `npm run build`, and the output directory to `dist`. The rewrite keeps requests same-origin in the browser and uses the existing backend origin and environment settings.

## Checks and attribution

Run `python -m pytest -q` in `bakend3` and `npm run lint` and `npm run build` in `frontend`.

Routing comes from [OSRM](https://routing.openstreetmap.de/about.html) using data from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Map services and data are available from the [U.S. Geological Survey, National Geospatial Program](https://www.usgs.gov/programs/national-geospatial-program/national-map). OpenStreetMap supplies fallback tiles. Forecast data comes from [Open-Meteo](https://open-meteo.com/). The offline US city index comes from [GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Street-address geocoding uses the [US Census Geocoder](https://www.census.gov/data/developers/data-sets/Geocoding-services.html).
