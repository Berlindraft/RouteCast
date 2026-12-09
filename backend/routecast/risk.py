from bisect import bisect_right

LEVELS = ("Low", "Moderate", "High", "Severe", "No travel")


def classify(wind: float, rain: float, snow: float, load: float) -> int:
    wind_risk = bisect_right((25, 35, 45, 55), wind)
    if wind_risk == 3 and load > 30_000:
        wind_risk = 4
    elif wind_risk == 2 and load > 40_000:
        wind_risk = 3

    # Exact 1 inch of rain and 3 inches of snow are Severe in the brief.
    rain_risk = 4 if rain > 1 else bisect_right((0.10, 0.25, 0.50), rain)
    snow_risk = 4 if snow > 3 else bisect_right((0.5, 1.0, 2.0), snow)
    return max(wind_risk, rain_risk, snow_risk)


def recommend(routes):
    eligible = [route for route in routes if not route["blocked"] and not route["unknown_miles"]]
    if not eligible:
        return None
    return min(eligible, key=lambda route: (
        route["risk_miles"][3], route["risk_miles"][2],
        route["average_risk"], route["duration_seconds"],
    ))["id"]
