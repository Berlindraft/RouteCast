# RouteCast

RouteCast compares road routes using the weather a driver is expected to encounter along the way. Enter a US origin and destination, departure time, time zone, cargo weight, and checkpoint spacing. The planner combines route geometry, estimated checkpoint arrival times, hourly weather, and load-specific risk. The map compares alternatives and provides a 48-hour forecast view.

The React frontend lives in [`frontend/`](frontend/) and the standalone FastAPI planner lives in [`backend/`](backend/). The planner exposes `POST /api/routecast/plan` with `Content-Type: application/json` and `X-App-ID: routecast`. It runs without a database, credentials, or API keys.

[Live app](https://routecast.pages.dev/)

## Run locally

From the repository root, create and activate a virtual environment with Python 3.11 or later.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m uvicorn main:create_app --factory --app-dir backend --port 8080
```

On macOS or Linux, use `source .venv/bin/activate` to activate the environment. In a second terminal, start the frontend from the repository root with Node.js 22.12 or later.

```powershell
cd frontend
npm ci
npm run dev
```

Open [RouteCast on Vite](http://localhost:5173/). Vite forwards planner requests to port 8080 by default. If you start Uvicorn on a different port, set the same `PORT` in the terminal before starting Vite. The opening Denver–Salt Lake City example uses real OSRM routes and simulated weather. Select **Compare routes** for live forecasts. Check the backend at [`/health`](http://127.0.0.1:8080/health).

## Planning model

- OSRM returns standard driving routes and segment durations. If the OSRM host is unavailable, Valhalla supplies the routes and travel times, and checkpoint ETAs are estimated from each leg’s duration and distance. The planner seeks up to three distinct routes and reports fewer when alternatives cannot be found. It does not certify truck clearance, road closures, or gross vehicle weight restrictions.
- RouteCast checks every 10, 25, or 50 miles and includes both endpoints. Scoring uses the closest hourly forecast to each checkpoint ETA. Each interval takes its endpoints' higher risk. Missing readings are marked unknown and exclude that route from a recommendation.
- Routes with No Travel miles are excluded. Remaining routes are ranked by Severe miles, High miles, distance-weighted average risk, and travel time, in that order. Wind escalation follows the supplied cargo-weight thresholds. At shared rain and snow cutoffs, the higher category applies, except for the brief's explicit upper bounds of 1 in/hr rain and 3 in/hr snow.
- The heatmap displays estimated weather risk at a selected forecast hour from departure through hour 48. Route summaries use each checkpoint's own ETA. Dragging the slider redraws existing data locally.
- If Open-Meteo is unavailable, the planner uses NOAA/NWS forecasts. It expands forecast periods into hourly samples and averages precipitation and snowfall over each source period. Liquid-equivalent precipitation serves as a rain-rate estimate when the forecast shows rain or mixed conditions. Missing observations remain unknown.

## Deploy

The live frontend forwards planner requests to the existing Render deployment. On Cloudflare Pages, set the project root to `frontend`, build with `npm run build`, and publish `dist`. Vite copies the Pages Worker and route manifest into the build.

To host the standalone planner, start it from the repository root with `python -m uvicorn main:create_app --factory --app-dir backend --host 0.0.0.0 --port 8080`, using the port assigned by your host. Update the upstream URL in [the Pages Worker](frontend/public/_worker.js) or [Vercel rewrite](frontend/vercel.json) to point to that deployment.

## Checks and attribution

Install `requirements-dev.txt` in the backend environment, then run `python -m pytest -q` from `backend/`. Run `npm run lint` and `npm run build` from `frontend/`.

Routing comes from [OSRM](https://routing.openstreetmap.de/about.html) and [Valhalla](https://valhalla.github.io/valhalla/) using data from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Map services and data are available from the [U.S. Geological Survey, National Geospatial Program](https://www.usgs.gov/programs/national-geospatial-program/national-map). OpenStreetMap supplies fallback tiles. Forecast data comes from [Open-Meteo](https://open-meteo.com/) and the [NOAA/NWS National Digital Forecast Database](https://digital.weather.gov/xml/). The offline US city index comes from [GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Street-address geocoding uses the [US Census Geocoder](https://www.census.gov/data/developers/data-sets/Geocoding-services.html).
