import asyncio
from datetime import date, datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app
from routecast.dto import PlanRequest
from routecast.geometry import METERS_PER_MILE, Road, checkpoint_distances
from routecast.providers import Providers
from routecast.risk import classify, recommend
from routecast.service import assess_routes


@pytest.mark.parametrize(("wind", "rain", "snow", "load", "level"), [
    (55, 0, 0, 0, 4), (45, 0, 0, 30_001, 4), (54, 0, 0, 30_000, 3),
    (35, 0, 0, 40_001, 3), (44, 0, 0, 40_000, 2), (0, 1, 0, 1, 3),
    (0, 0, 3, 1, 3), (0, 1.01, 0, 1, 4), (0, 0, 3.01, 1, 4),
])
def test_thresholds(wind, rain, snow, load, level):
    assert classify(wind, rain, snow, load) == level


def test_recommendation_uses_order_and_excludes_no_travel_and_unknown():
    options = [
        {"id": "A", "blocked": True, "unknown_miles": 0, "risk_miles": [0, 0, 0, 0, 1],
         "average_risk": 0, "duration_seconds": 1},
        {"id": "B", "blocked": False, "unknown_miles": 0, "risk_miles": [0, 0, 0, 5, 0],
         "average_risk": 0.5, "duration_seconds": 200},
        {"id": "C", "blocked": False, "unknown_miles": 0, "risk_miles": [0, 0, 20, 0, 0],
         "average_risk": 1.5, "duration_seconds": 300},
    ]
    assert recommend(options) == "C"
    options[2]["unknown_miles"] = 1
    assert recommend(options) == "B"
    options[1]["blocked"] = True
    assert recommend(options) is None


def test_eta_forecast_is_separate_from_heatmap_and_segments_cover_road():
    departure = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
    trip = PlanRequest(origin="Denver, CO", destination="Boulder, CO", departure=departure, load_lbs=31_000)
    end = METERS_PER_MILE * 50
    road = Road([(-105, 40), (-105.5, 40), (-106, 40)], end, 7200, [0, end / 2, end], [0, 3600, 7200])
    assert checkpoint_distances(road, 25) == [0, end / 2, end]
    t = int(departure.timestamp())
    base = {t: (15, 0, 0), t + 3600: (15, 0, 0), t + 7200: (15, 0, 0)}
    weather = {(-105, 40): base, (-105.5, 40): {**base, t + 3600: (46, 0, 0)}, (-106, 40): base}
    plan = assess_routes(trip, [road], weather)
    assert len(plan["forecast_times"]) == 49
    assert plan["routes"][0]["checkpoints"][1]["weather"][0] == 4
    assert plan["forecast_series"][1][0][0] == 0
    assert plan["routes"][0]["risk_miles"] == [0, 0, 0, 0, 50]
    assert plan["recommended_id"] is None


def test_standalone_endpoint_uses_app_header_and_error_shape():
    class FakeService:
        async def plan(self, trip):
            return {"origin": trip.origin, "departure": trip.departure.isoformat()}

    app = create_app(FakeService())
    assert set(app.openapi()["paths"]) == {"/health", "/api/routecast/plan"}
    client = TestClient(app)
    path = "/api/routecast/plan"
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post(path, json={}).json() == {"error": "X-App-ID must match the route"}
    headers = {"X-App-ID": "routecast"}
    assert client.post(path, headers=headers, json={}).status_code == 400
    data = {"origin": " Denver, CO ", "destination": "Boulder, CO",
            "departure": "2026-12-09T07:00:00-07:00", "load_lbs": 36_000, "interval_miles": 10}
    response = client.post(path, headers=headers, json=data)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"origin": "Denver, CO", "departure": "2026-12-09T14:00:00+00:00"}


def test_routing_falls_back_after_a_connection_failure():
    async def run():
        seen_hosts = []

        def respond(request):
            seen_hosts.append(request.url.host)
            if request.url.host == "routing.openstreetmap.de":
                raise httpx.ConnectError("Unavailable", request=request)
            payload = {"trip": {"legs": [{"shape": "??o}@?", "summary": {"length": 0.111, "time": 10}}]}}
            return httpx.Response(200, json=payload)

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            roads = await Providers().routes(client, (0, 0), (0, 0.001), "Origin", "Destination")
        assert seen_hosts == ["routing.openstreetmap.de", "valhalla1.openstreetmap.de"]
        assert len(roads) == 1
        assert roads[0].provider == "Valhalla"
        assert roads[0].points == [(0, 0), (0, 0.001)]
        assert roads[0].position(55.5) == ((0, 0.0005), 5)

    asyncio.run(run())


def test_weather_falls_back_when_open_meteo_is_rate_limited():
    payload = """<dwml><data>
      <location><location-key>point1</location-key><point latitude="39.74" longitude="-104.98"/></location>
      <time-layout><layout-key>hourly</layout-key>
        <start-valid-time>2026-12-09T12:00:00+00:00</start-valid-time>
        <start-valid-time>2026-12-09T13:00:00+00:00</start-valid-time>
      </time-layout>
      <time-layout><layout-key>period</layout-key>
        <start-valid-time>2026-12-09T12:00:00+00:00</start-valid-time>
        <end-valid-time>2026-12-09T18:00:00+00:00</end-valid-time>
      </time-layout>
      <parameters applicable-location="point1">
        <wind-speed type="sustained" time-layout="hourly"><value>10</value><value>20</value></wind-speed>
        <precipitation type="liquid" time-layout="period"><value>0.6</value></precipitation>
        <precipitation type="snow" time-layout="period"><value>1.2</value></precipitation>
        <weather time-layout="hourly"><weather-conditions><value weather-type="snow"/></weather-conditions>
          <weather-conditions><value weather-type="rain"/></weather-conditions></weather>
      </parameters>
    </data></dwml>"""

    async def run():
        hosts = []

        def respond(request):
            hosts.append(request.url.host)
            if request.url.host == "api.open-meteo.com":
                return httpx.Response(429, headers={"Retry-After": "60"})
            return httpx.Response(200, text=payload)

        point = (-104.985, 39.739)
        day = date(2026, 12, 9)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            providers = Providers()
            forecast, source = await providers.forecast(client, [point], day, day)
            await providers.forecast(client, [point], day, day)
        assert hosts == ["api.open-meteo.com", "digital.weather.gov", "digital.weather.gov"]
        assert source == "NOAA/NWS"
        noon = int(datetime(2026, 12, 9, 12, tzinfo=timezone.utc).timestamp())
        assert forecast[point][noon] == pytest.approx((11.50779, 0, 0.2))
        assert forecast[point][noon + 3600] == pytest.approx((23.01558, 0.1, 0.2))
        assert noon + 7200 not in forecast[point]

    asyncio.run(run())
