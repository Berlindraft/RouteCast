from datetime import datetime, time, timedelta, timezone
from math import isfinite
from xml.etree import ElementTree as ET

NDFD_URL = "https://digital.weather.gov/xml/sample_products/browser_interface/ndfdXMLclient.php"
HOUR = 3600
MPH_PER_KNOT = 1.150779
LIQUID_TYPES = {"rain", "rain showers", "drizzle", "thunderstorms", "freezing rain", "freezing drizzle"}
FROZEN_TYPES = {"snow", "snow showers", "ice pellets", "blowing snow", "snow squalls"}


def _timestamp(value):
    return int(datetime.fromisoformat(value).timestamp())


def _layouts(root):
    layouts = {}
    for node in root.findall(".//time-layout"):
        starts = [_timestamp(item.text) for item in node.findall("start-valid-time")]
        ends = [_timestamp(item.text) for item in node.findall("end-valid-time")]
        if len(ends) != len(starts):
            ends = [*(min(b, a + 6 * HOUR) for a, b in zip(starts, starts[1:])),
                    starts[-1] + HOUR] if starts else []
        layouts[node.findtext("layout-key")] = list(zip(starts, ends))
    return layouts


def _expand(series, layouts, field):
    if series is None:
        return {}
    ranges = layouts.get(series.get("time-layout"), [])
    cells = series.findall("weather-conditions" if field == "weather" else "value")
    hours = {}
    for (start, end), cell in zip(ranges, cells):
        if end <= start:
            continue
        if field == "weather":
            value = {item.get("weather-type") for item in cell.findall("value")}
        else:
            try:
                value = float(cell.text)
            except (TypeError, ValueError):
                continue
            if not isfinite(value) or value < 0:
                continue
            if field == "wind":
                value *= MPH_PER_KNOT
            else:
                value *= HOUR / (end - start)
        for stamp in range((start + HOUR - 1) // HOUR * HOUR, end, HOUR):
            hours[stamp] = value
    return hours


def parse_ndfd(content, points):
    root = ET.fromstring(content)
    layouts = _layouts(root)
    locations = root.findall(".//location")
    if len(locations) != len(points):
        return {}
    parameters = {node.get("applicable-location"): node for node in root.findall(".//parameters")}
    results = {}
    for (lon, lat), node in zip(points, locations):
        location = node.find("point")
        if location is None or (
            abs(float(location.get("longitude")) - lon) > 0.011
            or abs(float(location.get("latitude")) - lat) > 0.011
        ):
            continue
        series = parameters.get(node.findtext("location-key"))
        if series is None:
            continue
        wind = _expand(series.find("wind-speed[@type='sustained']"), layouts, "wind")
        liquid = _expand(series.find("precipitation[@type='liquid']"), layouts, "precipitation")
        snow = _expand(series.find("precipitation[@type='snow']"), layouts, "precipitation")
        weather = _expand(series.find("weather"), layouts, "weather")
        hourly = {}
        for stamp in wind.keys() & liquid.keys() & snow.keys():
            conditions = weather.get(stamp, set())
            frozen_only = conditions & FROZEN_TYPES and not conditions & LIQUID_TYPES
            rain = 0.0 if frozen_only else liquid[stamp]
            hourly[stamp] = wind[stamp], rain, snow[stamp]
        results[(lon, lat)] = hourly
    return results


async def ndfd_forecast(client, points, start, end):
    first = datetime.combine(start, time.min, timezone.utc) - timedelta(hours=6)
    last = datetime.combine(end, time.min, timezone.utc) + timedelta(hours=30)
    response = await client.get(NDFD_URL, params={
        "listLatLon": " ".join(f"{lat},{lon}" for lon, lat in points),
        "product": "time-series", "begin": first.strftime("%Y-%m-%dT%H:%M:%S"),
        "end": last.strftime("%Y-%m-%dT%H:%M:%S"), "Unit": "e",
        "wspd": "wspd", "qpf": "qpf", "snow": "snow", "wx": "wx",
    })
    response.raise_for_status()
    return parse_ndfd(response.content, points)
