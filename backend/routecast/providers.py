import asyncio
import csv
import gzip
import logging
import re
from functools import lru_cache
from math import cos, isfinite, radians
from pathlib import Path
from xml.etree.ElementTree import ParseError

import httpx

from .errors import PlanningError
from .geometry import METERS_PER_MILE, Point, distinct_roads, road_from_osrm, road_from_valhalla
from .ndfd import ndfd_forecast

ROUTING_URL = "https://routing.openstreetmap.de/routed-car/route/v1/driving"
VALHALLA_URL = "https://valhalla1.openstreetmap.de/route"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
PLACE_FILE = Path(__file__).with_name("us-places.csv.gz")
logger = logging.getLogger("bakend.routecast.providers")
SAMPLE_WAYPOINTS = {
    frozenset((("denver", "CO"), ("salt lake city", "UT"))): (-107.5464, 40.5152),  # Craig, CO
}


def normalize(value: str) -> str:
    return re.sub(r"[^\w]+", " ", value.casefold()).strip()


@lru_cache(maxsize=1)
def places():
    index = {}
    with gzip.open(PLACE_FILE, "rt", encoding="utf-8", newline="") as handle:
        for name, state, lon, lat, population in csv.reader(handle):
            key = normalize(name), state
            value = int(population), (float(lon), float(lat))
            if key not in index or index[key][0] < value[0]:
                index[key] = value
    return index


class Providers:
    def __init__(self):
        self.route_lock = asyncio.Lock()
        self.next_route_call = 0
        self.weather_slots = asyncio.Semaphore(4)
        self.open_meteo_retry_at = 0

    async def locate(self, client: httpx.AsyncClient, label: str) -> Point:
        city, separator, state = label.rpartition(",")
        if separator and len(state.strip()) == 2 and "," not in city and not re.search(r"\d", city):
            key = normalize(city), state.strip().upper()
            match = (await asyncio.to_thread(places)).get(key)
            if match is not None:
                return match[1]
        if not re.search(r"\d", label):
            raise PlanningError(422, f'Use a US city and two-letter state code for “{label}”.')
        response = await client.get(CENSUS_URL, params={
            "address": label, "benchmark": "Public_AR_Current", "format": "json",
        })
        response.raise_for_status()
        matches = response.json()["result"]["addressMatches"]
        if not matches:
            raise PlanningError(422, f'Could not match address “{label}”.')
        coords = matches[0]["coordinates"]
        return coords["x"], coords["y"]

    async def _wait_for_route_slot(self):
        async with self.route_lock:
            clock = asyncio.get_running_loop()
            await asyncio.sleep(max(0, self.next_route_call - clock.time()))
            self.next_route_call = clock.time() + 1.1

    async def _road_request(self, client, points, alternatives):
        coords = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in points)
        await self._wait_for_route_slot()
        response = await client.get(f"{ROUTING_URL}/{coords}", params={
            "alternatives": alternatives, "geometries": "geojson", "overview": "full",
            "steps": "false", "annotations": "distance,duration",
        })
        payload = response.json()
        if payload.get("code") in {"NoRoute", "NoSegment"}:
            return []
        response.raise_for_status()
        if payload.get("code") != "Ok":
            raise PlanningError(502, "Routing provider returned an unexpected result.")
        return [road for item in payload.get("routes", []) if (road := road_from_osrm(item)) is not None]

    async def _valhalla_request(self, client, points, alternatives):
        await self._wait_for_route_slot()
        response = await client.post(VALHALLA_URL, json={
            "locations": [{"lat": lat, "lon": lon} for lon, lat in points],
            "costing": "auto", "units": "kilometers", "alternates": alternatives,
            "directions_type": "none",
        })
        payload = response.json()
        if response.status_code == 400 and payload.get("error_code") in {171, 442, 443}:
            return []
        response.raise_for_status()
        trips = [payload["trip"], *(item["trip"] for item in payload.get("alternates", []))]
        return [road for trip in trips if (road := road_from_valhalla(trip)) is not None]

    async def routes(self, client, start, end, origin, destination):
        planner = self._road_request
        try:
            options = await planner(client, [start, end], 2)
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError, KeyError, TypeError, PlanningError):
            planner = self._valhalla_request
            options = await planner(client, [start, end], 2)
        routes = distinct_roads(options)
        if not routes:
            raise PlanningError(422, "No road route was found between these locations.")
        primary = routes[0]
        if primary.distance > 3000 * METERS_PER_MILE:
            raise PlanningError(422, "Choose a trip within 3,000 road miles.")
        if len(routes) >= 3 or primary.distance < 50 * METERS_PER_MILE:
            return routes[:3]

        labels = frozenset((normalize(city), state.strip().upper())
                           for label in (origin, destination)
                           for city, _, state in [label.rpartition(",")])
        waypoint = SAMPLE_WAYPOINTS.get(labels)
        middle, _ = primary.position(primary.distance * 0.5)
        lon_scale = max(0.4, cos(radians(middle[1])))
        dx, dy = (end[0] - start[0]) * lon_scale, end[1] - start[1]
        length = max((dx * dx + dy * dy) ** 0.5, 0.001)
        offset = min(0.75, primary.distance / 1_300_000)
        detours = [(middle[0] - side * dy / length * offset / lon_scale,
                    middle[1] + side * dx / length * offset) for side in (1, -1)]
        candidates = [point for point in (waypoint, *detours) if point][:2]
        for point in candidates:
            try:
                extra = await planner(client, [start, point, end], 0)
            except (httpx.HTTPError, ValueError, KeyError, TypeError, PlanningError):
                break
            routes = distinct_roads(routes + [road for road in extra if road.distance <= primary.distance * 1.65])
            if len(routes) >= 3:
                break
        return routes[:3]

    async def _forecast_batch(self, client, points, start, end):
        async with self.weather_slots:
            clock = asyncio.get_running_loop()
            if clock.time() < self.open_meteo_retry_at:
                return {}
            response = await client.get(WEATHER_URL, params={
                "latitude": ",".join(str(lat) for lon, lat in points),
                "longitude": ",".join(str(lon) for lon, lat in points),
                "hourly": "wind_speed_10m,rain,snowfall", "wind_speed_unit": "mph",
                "timezone": "UTC", "timeformat": "unixtime",
                "start_date": start.isoformat(), "end_date": end.isoformat(),
            })
            if response.status_code == 429:
                hint = response.headers.get("Retry-After", "")
                seconds = int(hint) if hint.isascii() and hint.isdecimal() else 3600
                self.open_meteo_retry_at = clock.time() + max(1, seconds)
                logger.warning("Open-Meteo rate limited RouteCast. Using NWS forecasts.")
                return {}
            response.raise_for_status()
        data = response.json()
        if isinstance(data, dict):
            data = [data]
        if len(data) != len(points):
            raise PlanningError(502, "Weather provider returned incomplete checkpoint data.")
        result = {}
        for point, location in zip(points, data):
            hourly = location["hourly"]
            result[point] = {
                t: (wind, rain / 25.4, snow / 2.54)
                for t, wind, rain, snow in zip(hourly["time"], hourly["wind_speed_10m"],
                                               hourly["rain"], hourly["snowfall"])
                if all(isinstance(value, (float, int)) and isfinite(value) and value >= 0
                       for value in (wind, rain, snow))
            }
        return result

    async def forecast(self, client, points, start, end):
        async def fetch(batch):
            try:
                primary = await self._forecast_batch(client, batch, start, end)
                if any(primary.values()):
                    return primary, "Open-Meteo"
            except (httpx.HTTPError, PlanningError, ValueError, KeyError, TypeError) as exc:
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                logger.warning("Open-Meteo batch failed: error=%s status=%s cause=%s",
                               type(exc).__name__, status, exc.__cause__)
            try:
                async with self.weather_slots:
                    fallback = await ndfd_forecast(client, batch, start, end)
                return fallback, "NOAA/NWS"
            except (httpx.HTTPError, ParseError, ValueError, KeyError, TypeError) as exc:
                logger.warning("NWS forecast batch failed: error=%s", type(exc).__name__)
                return {}, None

        batches = [points[index:index + 32] for index in range(0, len(points), 32)]
        forecasts = await asyncio.gather(*(fetch(batch) for batch in batches))
        combined = {point: hourly for part, _ in forecasts for point, hourly in part.items()}
        if not any(combined.values()):
            raise PlanningError(502, "Forecasts are temporarily unavailable. Try again shortly.")
        sources = dict.fromkeys(source for part, source in forecasts if source and any(part.values()))
        return combined, " and ".join(sources)
