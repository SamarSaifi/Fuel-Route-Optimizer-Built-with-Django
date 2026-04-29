from dataclasses import asdict

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteRequestSerializer
from .services import geocoding, routing_service
from .services.optimizer import optimize


class RouteOptimizerView(APIView):
    """POST /api/route/

    Body: {"start_location": "...", "finish_location": "..."}
    Returns optimal fuel stops, total cost, distance, and the route polyline.
    """

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        start = serializer.validated_data["start_location"]
        finish = serializer.validated_data["finish_location"]

        try:
            start_pt = geocoding.geocode(start)
            end_pt = geocoding.geocode(finish)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST
            )

        # USA-only validation
        if not self.is_us_location(start_pt.label) or not self.is_us_location(end_pt.label):
            return Response(
                {"detail": "Please enter start and finish locations within the USA only."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            # Single external API call for the entire request.
            route = routing_service.get_route(
                start_pt.lng,
                start_pt.lat,
                end_pt.lng,
                end_pt.lat
            )
        except RuntimeError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY
            )

        try:
            result = optimize(route)
        except RuntimeError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY
            )

        return Response({
            "start": {
                "label": start_pt.label,
                "lat": start_pt.lat,
                "lng": start_pt.lng
            },
            "finish": {
                "label": end_pt.label,
                "lat": end_pt.lat,
                "lng": end_pt.lng
            },
            "total_distance_miles": result.total_distance_miles,
            "total_fuel_cost": result.total_fuel_cost,
            "total_gallons": result.total_gallons,
            "fuel_stops": [asdict(s) for s in result.fuel_stops],
            "route_geometry": route.geometry,
        })

    def is_us_location(self, label):
        label = label.lower()

        non_us_keywords = [
            "canada",
            "toronto",
            "ontario",
            "mexico",
            "india",
            "uk",
            "united kingdom"
        ]

        for keyword in non_us_keywords:
            if keyword in label:
                return False

        return True