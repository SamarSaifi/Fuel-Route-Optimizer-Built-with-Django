"""Geocoding helpers.

Strategy:
- For free-form input ("Chicago, IL"), look up against the bundled
  US-cities database first (instant, offline). This covers nearly all
  realistic inputs.
- Fall back to Nominatim (OpenStreetMap) only when the offline lookup
  fails. Nominatim is rate-limited (1 req/sec) but we only hit it for
  unknown inputs.
"""
from __future__ import annotations

import csv
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

import requests
from django.conf import settings


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
US_CITIES_CSV = DATA_DIR / "us_cities.csv"

_STATE_NAME_TO_CODE = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "district of columbia": "DC", "florida": "FL", "georgia": "GA", "hawaii": "HI",
    "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lng: float
    label: str


_cities_lock = threading.Lock()
_cities_index: Optional[dict[tuple[str, str], tuple[float, float]]] = None


def _load_cities() -> dict[tuple[str, str], tuple[float, float]]:
    global _cities_index
    if _cities_index is not None:
        return _cities_index
    with _cities_lock:
        if _cities_index is not None:
            return _cities_index
        idx: dict[tuple[str, str], tuple[float, float]] = {}
        with US_CITIES_CSV.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = (row["CITY"].strip().upper(), row["STATE_CODE"].strip().upper())
                if key not in idx:
                    idx[key] = (float(row["LATITUDE"]), float(row["LONGITUDE"]))
        _cities_index = idx
        return idx


def _normalize_state(token: str) -> Optional[str]:
    token = token.strip().lower()
    if not token:
        return None
    if len(token) == 2:
        return token.upper()
    return _STATE_NAME_TO_CODE.get(token)


def _parse_city_state(query: str) -> Optional[tuple[str, str]]:
    """Return (CITY_UPPER, STATE_CODE) parsed from inputs like 'Chicago, IL'."""
    if "," in query:
        parts = [p.strip() for p in query.split(",") if p.strip()]
    else:
        parts = re.split(r"\s+", query.strip())
        if len(parts) >= 2:
            parts = [" ".join(parts[:-1]), parts[-1]]
    if len(parts) < 2:
        return None
    city, state_token = parts[0], parts[-1]
    state = _normalize_state(state_token)
    if not state:
        return None
    return city.strip().upper(), state


@lru_cache(maxsize=1024)
def geocode(query: str) -> GeoPoint:
    """Geocode a free-form US location string.

    Raises ValueError if the location can't be resolved.
    """
    if not query or not query.strip():
        raise ValueError("Empty location")

    parsed = _parse_city_state(query)
    if parsed:
        coords = _load_cities().get(parsed)
        if coords:
            return GeoPoint(lat=coords[0], lng=coords[1], label=f"{parsed[0].title()}, {parsed[1]}")

    # Fallback: hit Nominatim (only when offline lookup misses).
    try:
        resp = requests.get(
            f"{settings.NOMINATIM_BASE_URL}/search",
            params={"q": query, "format": "json", "limit": 1, "countrycodes": "us"},
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        raise ValueError(f"Geocoding service unavailable: {exc}") from exc

    if not data:
        raise ValueError(f"Could not geocode location: {query!r}")

    item = data[0]
    return GeoPoint(
        lat=float(item["lat"]),
        lng=float(item["lon"]),
        label=item.get("display_name", query),
    )
