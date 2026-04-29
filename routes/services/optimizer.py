"""Fuel-stop optimizer.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple

from django.conf import settings

from .fuel_service import Station, haversine_miles, load_stations
from .routing_service import Route


@dataclass
class FuelStop:
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lng: float
    distance_from_start_miles: float
    segment_gallons: float
    segment_cost: float


@dataclass
class OptimizationResult:
    total_distance_miles: float
    total_fuel_cost: float
    total_gallons: float
    fuel_stops: List[FuelStop]


# --- spatial bucketing ---

def _bucket(lat: float, lng: float) -> Tuple[int, int]:
    return (int(lat), int(lng))


def _build_station_grid(stations: List[Station]) -> dict[Tuple[int, int], List[Station]]:
    grid: dict[Tuple[int, int], List[Station]] = {}
    for s in stations:
        grid.setdefault(_bucket(s.lat, s.lng), []).append(s)
    return grid


def _cumulative_miles(geometry: List[Tuple[float, float]]) -> List[float]:
    """Return a list[i] = miles from start to vertex i."""
    cum = [0.0]
    for i in range(1, len(geometry)):
        lng1, lat1 = geometry[i - 1]
        lng2, lat2 = geometry[i]
        cum.append(cum[-1] + haversine_miles(lat1, lng1, lat2, lng2))
    return cum


def _vertex_at_mile(
    geometry: List[Tuple[float, float]],
    cum: List[float],
    target_miles: float,
) -> int:
    """Binary-search for the polyline vertex closest to target_miles."""
    lo, hi = 0, len(cum) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if cum[mid] < target_miles:
            lo = mid + 1
        else:
            hi = mid
    return lo


def _candidate_stations_near_vertex(
    geometry: List[Tuple[float, float]],
    cum: List[float],
    center_idx: int,
    grid: dict[Tuple[int, int], List[Station]],
    radius_miles: float,
    window_miles: float,
) -> List[Tuple[Station, float, float]]:
    """Find stations within `radius_miles` of any polyline vertex within
    `window_miles` of cum[center_idx].

    Returns list of (station, distance_to_route_miles, route_mile_at_match).
    """
    target_mile = cum[center_idx]
    n = len(geometry)

    # restrict polyline scan window
    left = center_idx
    while left > 0 and target_mile - cum[left - 1] <= window_miles:
        left -= 1
    right = center_idx
    while right < n - 1 and cum[right + 1] - target_mile <= window_miles:
        right += 1

    # collect candidate buckets from polyline window
    buckets: set[Tuple[int, int]] = set()
    for i in range(left, right + 1):
        lng, lat = geometry[i]
        b = _bucket(lat, lng)
        # widen by 1 cell to catch stations near boundaries
        for dlat in (-1, 0, 1):
            for dlng in (-1, 0, 1):
                buckets.add((b[0] + dlat, b[1] + dlng))

    # de-dup candidate stations
    seen: set[str] = set()
    results: List[Tuple[Station, float, float]] = []
    for b in buckets:
        for s in grid.get(b, ()):
            if s.id in seen:
                continue
            # find min distance from station to any vertex in window
            best_d = float("inf")
            best_mile = 0.0
            for i in range(left, right + 1):
                lng, lat = geometry[i]
                d = haversine_miles(s.lat, s.lng, lat, lng)
                if d < best_d:
                    best_d = d
                    best_mile = cum[i]
                    if best_d <= 1.0:  # close enough; stop early
                        break
            if best_d <= radius_miles:
                seen.add(s.id)
                results.append((s, best_d, best_mile))
    return results


def optimize(route: Route) -> OptimizationResult:
    mpg = settings.VEHICLE_MPG
    tank_range = settings.VEHICLE_RANGE_MILES
    refuel_interval = settings.REFUEL_INTERVAL_MILES
    radius = settings.STATION_SEARCH_RADIUS_MILES

    total_miles = route.distance_miles

    # If the entire trip fits in one tank, no refuel needed.
    if total_miles <= tank_range:
        gallons = total_miles / mpg
        return OptimizationResult(
            total_distance_miles=round(total_miles, 2),
            total_fuel_cost=0.0,  # no fuel stop required => no quoted cost
            total_gallons=round(gallons, 2),
            fuel_stops=[],
        )

    geometry = route.geometry
    cum = _cumulative_miles(geometry)
    # Rescale cumulative distances to match OSRM's reported total.
    # (Haversine summed across many short segments is very close, but we
    # normalize so segment math matches the official total exactly.)
    if cum[-1] > 0:
        scale = total_miles / cum[-1]
        cum = [c * scale for c in cum]

    stations = load_stations()
    grid = _build_station_grid(stations)

    fuel_stops: List[FuelStop] = []
    distance_traveled_since_last_fill = 0.0
    last_stop_mile = 0.0
    next_target = refuel_interval

    while next_target < total_miles:
        # If we can already make it to the destination from the last stop, stop.
        if total_miles - last_stop_mile <= tank_range:
            break

        center_idx = _vertex_at_mile(geometry, cum, next_target)
        # Search a ±50mi window along the route around the target mile.
        candidates = _candidate_stations_near_vertex(
            geometry, cum, center_idx, grid,
            radius_miles=radius,
            window_miles=radius,
        )

        # Constraint: chosen station must be reachable from the previous
        # fuel point (or start) within tank_range.
        reachable = [
            (s, d, m) for (s, d, m) in candidates
            if (m - last_stop_mile) <= tank_range and m > last_stop_mile
        ]

        if not reachable:
            # Fallback: widen radius progressively before giving up.
            for wider in (radius * 2, radius * 4):
                candidates = _candidate_stations_near_vertex(
                    geometry, cum, center_idx, grid,
                    radius_miles=wider, window_miles=wider,
                )
                reachable = [
                    (s, d, m) for (s, d, m) in candidates
                    if (m - last_stop_mile) <= tank_range and m > last_stop_mile
                ]
                if reachable:
                    break

        if not reachable:
            # No station found in a tank's worth — advance the target and try
            # again. (Will eventually error out if truly impossible.)
            next_target += refuel_interval / 2
            if next_target - last_stop_mile > tank_range:
                raise RuntimeError(
                    f"No reachable fuel station within {tank_range} mi after mile "
                    f"{last_stop_mile:.0f}."
                )
            continue

        # Pick cheapest among reachable.
        chosen_station, _dist_to_route, chosen_mile = min(
            reachable, key=lambda t: (t[0].price, -t[2])  # price asc; prefer farther along
        )

        segment_miles = chosen_mile - last_stop_mile
        segment_gallons = segment_miles / mpg
        segment_cost = segment_gallons * chosen_station.price

        fuel_stops.append(FuelStop(
            name=chosen_station.name,
            address=chosen_station.address,
            city=chosen_station.city,
            state=chosen_station.state,
            price=round(chosen_station.price, 4),
            lat=chosen_station.lat,
            lng=chosen_station.lng,
            distance_from_start_miles=round(chosen_mile, 2),
            segment_gallons=round(segment_gallons, 2),
            segment_cost=round(segment_cost, 2),
        ))

        last_stop_mile = chosen_mile
        next_target = last_stop_mile + refuel_interval

    # Final leg from last fuel stop to destination uses the price of the
    # last stop's tank (already filled there).
    if fuel_stops:
        final_miles = total_miles - last_stop_mile
        final_gallons = final_miles / mpg
        final_cost = final_gallons * fuel_stops[-1].price
        # attribute the final leg's cost to the last fuel stop
        fuel_stops[-1] = FuelStop(
            **{**asdict(fuel_stops[-1]),
               "segment_gallons": round(fuel_stops[-1].segment_gallons + final_gallons, 2),
               "segment_cost": round(fuel_stops[-1].segment_cost + final_cost, 2)}
        )

    total_cost = round(sum(s.segment_cost for s in fuel_stops), 2)
    total_gallons = round(sum(s.segment_gallons for s in fuel_stops), 2)

    return OptimizationResult(
        total_distance_miles=round(total_miles, 2),
        total_fuel_cost=total_cost,
        total_gallons=total_gallons,
        fuel_stops=fuel_stops,
    )
