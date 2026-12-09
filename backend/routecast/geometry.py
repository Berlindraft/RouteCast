from bisect import bisect_left
from dataclasses import dataclass
from itertools import accumulate
from math import asin, cos, radians, sin, sqrt

METERS_PER_MILE = 1609.344
Point = tuple[float, float]


@dataclass
class Road:
    points: list[Point]
    distance: float
    seconds: float
    meters: list[float]
    elapsed: list[float]
    provider: str = "OSRM"

    def position(self, meters: float) -> tuple[Point, float]:
        index = max(1, min(bisect_left(self.meters, meters), len(self.points) - 1))
        start, end = self.meters[index - 1:index + 1]
        ratio = (meters - start) / (end - start) if end > start else 0
        before, after = self.points[index - 1:index + 1]
        point = tuple(a + ratio * (b - a) for a, b in zip(before, after))
        seconds = self.elapsed[index - 1] + ratio * (self.elapsed[index] - self.elapsed[index - 1])
        return point, seconds


def distance_between(a: Point, b: Point) -> float:
    lat1, lat2 = radians(a[1]), radians(b[1])
    lat_delta, lon_delta = lat2 - lat1, radians(b[0] - a[0])
    half = sin(lat_delta / 2) ** 2 + cos(lat1) * cos(lat2) * sin(lon_delta / 2) ** 2
    return 12_742_000 * asin(sqrt(min(1, half)))


def road_from_osrm(data) -> Road | None:
    points = [tuple(point[:2]) for point in data["geometry"]["coordinates"]]
    distance, seconds = data["distance"], data["duration"]
    if len(points) < 2 or distance <= 0 or seconds <= 0:
        return None
    annotations = [leg.get("annotation", {}) for leg in data["legs"]]
    meters = [value for annotation in annotations for value in annotation.get("distance", [])]
    durations = [value for annotation in annotations for value in annotation.get("duration", [])]
    if len(meters) != len(points) - 1 or not sum(meters):
        meters = [distance_between(a, b) for a, b in zip(points, points[1:])]
    if not sum(meters):
        return None
    if len(durations) != len(points) - 1 or not sum(durations):
        durations = meters
    distances, elapsed = list(accumulate(meters, initial=0)), list(accumulate(durations, initial=0))
    return Road(points, distance, seconds,
                [value * distance / distances[-1] for value in distances],
                [value * seconds / elapsed[-1] for value in elapsed])


def decode_polyline6(encoded: str) -> list[Point]:
    points = []
    coordinate = [0, 0]
    value, shift, axis = 0, 0, 0
    for character in encoded:
        chunk = ord(character) - 63
        if not 0 <= chunk <= 63 or shift > 30:
            raise ValueError("Invalid route polyline.")
        value |= (chunk & 31) << shift
        if chunk & 32:
            shift += 5
            continue
        coordinate[axis] += (value >> 1) ^ -(value & 1)
        value, shift = 0, 0
        if axis == 1:
            points.append((coordinate[1] / 1e6, coordinate[0] / 1e6))
        axis = 1 - axis
    if shift or axis:
        raise ValueError("Incomplete route polyline.")
    return points


def road_from_valhalla(trip) -> Road | None:
    points, meters, elapsed = [], [], []
    total_distance, total_seconds = 0.0, 0.0
    for leg in trip["legs"]:
        shape = decode_polyline6(leg["shape"])
        cumulative = list(accumulate(
            (distance_between(a, b) for a, b in zip(shape, shape[1:])), initial=0.0,
        ))
        if not cumulative[-1]:
            continue
        length, seconds = leg["summary"]["length"] * 1000, leg["summary"]["time"]
        if length <= 0 or seconds <= 0:
            continue
        start = int(bool(points) and points[-1] == shape[0])
        for point, distance in zip(shape[start:], cumulative[start:]):
            fraction = distance / cumulative[-1]
            points.append(point)
            meters.append(total_distance + fraction * length)
            elapsed.append(total_seconds + fraction * seconds)
        total_distance += length
        total_seconds += seconds
    if len(points) < 2:
        return None
    return Road(points, total_distance, total_seconds, meters, elapsed, "Valhalla")


def checkpoint_distances(road: Road, miles: int) -> list[float]:
    spacing = miles * METERS_PER_MILE
    return [index * spacing for index in range(int(road.distance // spacing) + 1)
            if index * spacing < road.distance - 0.001] + [road.distance]


def display_geometry(road: Road) -> list[Point]:
    return simplify(road.points, 0.00030 if road.distance > 80_000 else 0.00009)


def simplify(points: list[Point], tolerance: float) -> list[Point]:
    """Reduce map payloads without changing any checkpoint or ETA calculations."""
    if len(points) < 3:
        return points
    scale = cos(radians((points[0][1] + points[-1][1]) / 2))
    projected = [(lon * scale, lat) for lon, lat in points]
    keep = {0, len(points) - 1}
    pending = [(0, len(points) - 1)]
    while pending:
        start, end = pending.pop()
        (ax, ay), (bx, by) = projected[start], projected[end]
        dx, dy = bx - ax, by - ay
        squared_length = dx * dx + dy * dy
        limit, picked = tolerance * tolerance, None
        for index in range(start + 1, end):
            x, y = projected[index]
            fraction = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / squared_length)) if squared_length else 0
            deviation = (x - ax - dx * fraction) ** 2 + (y - ay - dy * fraction) ** 2
            if deviation > limit:
                limit, picked = deviation, index
        if picked is not None:
            keep.add(picked)
            pending.extend(((start, picked), (picked, end)))
    return [points[index] for index in sorted(keep)]


def fingerprint(road: Road) -> set[Point]:
    step = 6 * METERS_PER_MILE
    return {tuple(round(value, 2) for value in road.position(index * step)[0])
            for index in range(int(road.distance // step) + 1)}


def distinct_roads(roads: list[Road]) -> list[Road]:
    kept = []
    fingerprints = []
    for road in roads:
        points = fingerprint(road)
        if any(len(points & other) / min(len(points), len(other)) >= 0.90 for other in fingerprints):
            continue
        kept.append(road)
        fingerprints.append(points)
    return kept
