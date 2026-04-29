from django.test import TestCase
from unittest.mock import patch

from routes.services import geocoding
from routes.services.routing_service import Route
from routes.services.optimizer import optimize


class GeocodingTests(TestCase):
    def test_offline_city_state(self):
        pt = geocoding.geocode("Chicago, IL")
        self.assertAlmostEqual(pt.lat, 41.85, places=0)
        self.assertAlmostEqual(pt.lng, -87.65, places=0)

    def test_state_full_name(self):
        pt = geocoding.geocode("Houston, Texas")
        self.assertAlmostEqual(pt.lat, 29.76, places=0)

    def test_invalid_raises(self):
        # Bad input + Nominatim returns no results -> ValueError.
        with patch("routes.services.geocoding.requests.get") as g:
            g.return_value.json.return_value = []
            g.return_value.raise_for_status.return_value = None
            with self.assertRaises(ValueError):
                geocoding.geocode("zzzzz nowhere xx")


class OptimizerTests(TestCase):
    def _corridor_route(self, miles: float) -> Route:
        # Synthetic polyline along the I-55 / I-44 corridor (Chicago -> Dallas
        # -> Houston region) — passes through dense truck-stop territory so
        # the optimizer can always find candidates.
        waypoints = [
            (-87.65, 41.85),  # Chicago, IL
            (-90.20, 38.63),  # St Louis, MO
            (-94.58, 39.10),  # Kansas City, MO
            (-97.52, 35.47),  # Oklahoma City, OK
            (-96.80, 32.78),  # Dallas, TX
            (-95.36, 29.76),  # Houston, TX
            (-98.49, 29.42),  # San Antonio, TX
            (-106.49, 31.76), # El Paso, TX
        ]
        # densify
        geom = []
        for i in range(len(waypoints) - 1):
            a = waypoints[i]; b = waypoints[i + 1]
            for k in range(50):
                t = k / 50
                geom.append((a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t))
        geom.append(waypoints[-1])
        return Route(distance_miles=miles, duration_seconds=0, geometry=geom)

    def test_short_trip_no_stops(self):
        result = optimize(self._corridor_route(300))
        self.assertEqual(result.fuel_stops, [])
        self.assertEqual(result.total_fuel_cost, 0.0)

    def test_long_trip_has_stops_and_cost(self):
        # 1500 miles -> at least 2 fuel stops expected
        result = optimize(self._corridor_route(1500))
        self.assertGreaterEqual(len(result.fuel_stops), 2)
        self.assertGreater(result.total_fuel_cost, 0)
        # cost roughly equals gallons * average price; sanity-check it's
        # in the realistic $2-$6/gal * 150 gal = $300-$900 band
        self.assertGreater(result.total_fuel_cost, 200)
        self.assertLess(result.total_fuel_cost, 1500)

    def test_total_gallons_matches_distance(self):
        result = optimize(self._corridor_route(1500))
        self.assertAlmostEqual(result.total_gallons, 1500 / 10.0, places=0)


class APITests(TestCase):
    @patch("routes.views.routing_service.get_route")
    def test_post_route(self, mock_route):
        # Mock OSRM with a densified Chicago -> St Louis -> Houston polyline.
        wp = [(-87.65, 41.85), (-90.20, 38.63), (-95.36, 29.76)]
        geom = []
        for i in range(len(wp) - 1):
            a, b = wp[i], wp[i+1]
            for k in range(80):
                t = k / 80
                geom.append((a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t))
        geom.append(wp[-1])
        mock_route.return_value = Route(
            distance_miles=1080.0, duration_seconds=0, geometry=geom,
        )
        resp = self.client.post(
            "/api/route/",
            data={"start_location": "Chicago, IL", "finish_location": "Houston, TX"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("total_distance_miles", body)
        self.assertIn("total_fuel_cost", body)
        self.assertIn("fuel_stops", body)
        self.assertIn("route_geometry", body)
        # one OSRM call only
        self.assertEqual(mock_route.call_count, 1)

    def test_validation_error(self):
        resp = self.client.post("/api/route/", data={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)
