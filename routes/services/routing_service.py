"""Routing service.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import requests
from django.conf import settings


METERS_PER_MILE = 1609.344


@dataclass
class Route:
    distance_miles: float
    duration_seconds: float
    # geometry is a list of [lng, lat] pairs (GeoJSON order)
    geometry: List[Tuple[float, float]]


def get_route(start_lng: float, start_lat: float, end_lng: float, end_lat: float) -> Route:
    """Single OSRM call returning the full driving route."""
    url = (
        f"{settings.OSRM_BASE_URL}/route/v1/driving/"
        f"{start_lng},{start_lat};{end_lng},{end_lat}"
    )
    params = {"overview": "full", "geometries": "geojson", "steps": "false"}
    try:
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Routing service unavailable: {exc}") from exc

    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(f"No route found: {data.get('code')}")

    r = data["routes"][0]
    coords = [(float(c[0]), float(c[1])) for c in r["geometry"]["coordinates"]]
    return Route(
        distance_miles=r["distance"] / METERS_PER_MILE,
        duration_seconds=r["duration"],
        geometry=coords,
    )
