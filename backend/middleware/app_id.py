from shared.response.response import error


def require_app_id(request, app_id: str):
    if request.headers.get("x-app-id") != app_id:
        return error(400, "X-App-ID must match the route")
    return None
