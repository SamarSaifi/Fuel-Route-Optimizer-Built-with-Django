"""Fuel station catalog.

Stations are pre-geocoded at build time and stored in routes/data/stations.json.
Loaded once into memory at process start; lookups are O(N) but N ~ 6.6k so
this is sub-millisecond.
"""
from __future__ import annotations

import json
import math
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STATIONS_JSON = DATA_DIR / "stations.json"


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    address: str
    city: str
    state: str
    lat: float
    lng: float
    price: float


_lock = threading.Lock()
_cache: Optional[List[Station]] = None


def load_stations() -> List[Station]:
    global _cache
    if _cache is not None:
        return _cache
    with _lock:
        if _cache is not None:
            return _cache
        with STATIONS_JSON.open(encoding="utf-8") as f:
            raw = json.load(f)
        _cache = [Station(**r) for r in raw]
        return _cache


# --- distance helpers ---

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))
