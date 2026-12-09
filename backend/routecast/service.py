import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from .dto import PlanRequest
from .errors import PlanningError
from .geometry import METERS_PER_MILE, checkpoint_distances, display_geometry
from .providers import Providers
from .risk import LEVELS, classify, recommend


def forecast_hour(when):
    return (int(when.timestamp()) + 1800) // 3600 * 3600


def forecast_key(point):
    return tuple(round(value, 3) for value in point)


def weather_row(readings, load):
    if readings is None:
        return None
    return [classify(*readings, load), round(readings[0], 1), round(readings[1], 3), round(readings[2], 3)]


def timeline_for(departure):
    return [departure + timedelta(hours=hour) for hour in range(49)]


def assess_routes(trip, roads, forecast, mode="live", weather_source="Open-Meteo"):
    timeline = [forecast_hour(hour) for hour in timeline_for(trip.departure)]
    routes = []
    series_index = {}
    forecast_series = []

    def checkpoint(point, distance, seconds):
        key = forecast_key(point)
        hourly = forecast.get(key, {})
        if key not in series_index:
            series_index[key] = len(forecast_series)
            forecast_series.append([weather_row(hourly.get(t), trip.load_lbs) for t in timeline])
        eta = trip.departure + timedelta(seconds=seconds)
        return {
            "point": key, "mile": distance / METERS_PER_MILE, "eta": eta.isoformat(),
            "weather": weather_row(hourly.get(forecast_hour(eta)), trip.load_lbs),
            "series": series_index[key],
        }

    for index, road in enumerate(roads):
        checkpoints = []
        for distance in checkpoint_distances(road, trip.interval_miles):
            point, seconds = road.position(distance)
            checkpoints.append(checkpoint(point, distance, seconds))
        risk_miles = [0.0] * len(LEVELS)
        unknown_miles = 0.0
        segments = []
        for a, b in zip(checkpoints, checkpoints[1:]):
            mile_count = b["mile"] - a["mile"]
            known = a["weather"] is not None and b["weather"] is not None
            observed = [point["weather"][0] for point in (a, b) if point["weather"] is not None]
            # An observed No Travel condition always blocks, even beside a missing observation.
            level = max(observed) if known or 4 in observed else None
            if level is None:
                unknown_miles += mile_count
            else:
                risk_miles[level] += mile_count
            segments.append(level)

        known_miles = sum(risk_miles)
        routes.append({
            "id": chr(ord("A") + index), "miles": round(road.distance / METERS_PER_MILE, 1),
            "duration_seconds": round(road.seconds),
            "arrival": checkpoints[-1]["eta"],
            "risk_miles": [round(miles, 2) for miles in risk_miles],
            "average_risk": round(sum(level * miles for level, miles in enumerate(risk_miles)) / known_miles, 4)
                if known_miles else None,
            "unknown_miles": max(0.01, round(unknown_miles, 2)) if unknown_miles else 0,
            "blocked": risk_miles[4] > 0,
            "geometry": display_geometry(road), "checkpoints": checkpoints, "segments": segments,
        })

    return {
        "mode": mode, "trip": trip.model_dump(mode="json"), "routes": routes,
        "recommended_id": recommend(routes), "forecast_series": forecast_series,
        "forecast_times": [datetime.fromtimestamp(hour, timezone.utc).isoformat() for hour in timeline],
        "routing_profile": f"{roads[0].provider} standard driving",
        "weather_source": weather_source,
    }


class Service:
    def __init__(self, providers=None):
        self.providers = providers or Providers()
        self.planning_slots = asyncio.Semaphore(2)

    async def plan(self, trip: PlanRequest):
        now = datetime.now(timezone.utc)
        if not now - timedelta(minutes=15) <= trip.departure <= now + timedelta(days=4):
            raise PlanningError(422, "Choose a departure within the next four days.")
        async with self.planning_slots, httpx.AsyncClient(
            timeout=httpx.Timeout(12, connect=5), headers={"User-Agent": "RouteCast/1.0 (https://routecast.pages.dev)"},
        ) as client:
            start, end = await asyncio.gather(
                self.providers.locate(client, trip.origin), self.providers.locate(client, trip.destination),
            )
            if start == end:
                raise PlanningError(422, "Choose different origin and destination locations.")
            roads = await self.providers.routes(client, start, end, trip.origin, trip.destination)
            points = list(dict.fromkeys(
                forecast_key(road.position(distance)[0]) for road in roads
                for distance in checkpoint_distances(road, trip.interval_miles)
            ))
            latest = trip.departure + timedelta(seconds=max(48 * 3600, max(road.seconds for road in roads)))
            start_date = datetime.fromtimestamp(forecast_hour(trip.departure), timezone.utc).date()
            end_date = datetime.fromtimestamp(forecast_hour(latest), timezone.utc).date()
            forecast, weather_source = await self.providers.forecast(client, points, start_date, end_date)
            return assess_routes(trip, roads, forecast, weather_source=weather_source)
