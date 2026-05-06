import os

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from requests import RequestException

from api.services.routing_service import RoutingService
from api.services.fuel_service import FuelService
from api.services.optimization_service import OptimizationService
from api.utils.polyline_decoder import decode_polyline, encode_polyline


class RouteView(APIView):
    def post(self, request):
        data = request.data
        start = data.get('start')
        end = data.get('end')
        if not start or not end:
            return Response({'detail': 'start and end required'}, status=status.HTTP_400_BAD_REQUEST)

        if not os.environ.get('ORS_API_KEY'):
            return Response(
                {'detail': 'ORS_API_KEY missing'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        service = RoutingService()

        def parse_coord(val):
            # accepts (lat,lon) tuple or string "lat,lon"
            if isinstance(val, (list, tuple)) and len(val) == 2:
                return float(val[0]), float(val[1])
            if isinstance(val, str) and ',' in val:
                parts = [p.strip() for p in val.split(',')]
                if len(parts) >= 2:
                    try:
                        return float(parts[0]), float(parts[1])
                    except Exception:
                        return None
            return None

        start_coord = parse_coord(start) or service.geocode_address(start)
        end_coord = parse_coord(end) or service.geocode_address(end)
        try:
            route = service.get_route(start_coord, end_coord)
            geometry = route.get('geometry')
            distance_m = route.get('distance')
            distance_miles = round(distance_m / 1609.344, 2)

            # decode polyline and compute route points
            route_points = decode_polyline(geometry)
            route_polyline = encode_polyline(route_points) if route_points else geometry

            fuel_service = FuelService()
            fuel_service.load_fuel_data()

            optimizer = OptimizationService(fuel_service=fuel_service)
            stops, warning = optimizer.optimize(route_points, start_coord=start_coord, end_coord=end_coord)

            # If optimizer returned no stops and no warning, destination is within range
            if not stops and not warning:
                message = f"No refueling required (distance {distance_miles} mi is within {optimizer.max_range} mi tank range)"
            else:
                message = None

            total_cost = 0.0
            for i, s in enumerate(stops):
                total_cost += s.get('cost', 0.0)

            route_preview = [
                {'lat': round(lat, 5), 'lng': round(lon, 5)}
                for (lat, lon) in route_points[:20]
            ]

            response = {
                'distance_miles': distance_miles,
                'fuel_stops': stops,
                'total_cost': round(total_cost, 2),
                'route_polyline': route_polyline,
                'route_preview': route_preview,
            }
            # Attach route coordinate for each stop when available for easy mapping
            for s in response['fuel_stops']:
                ri = s.get('route_index')
                if ri is not None and ri < len(route_points):
                    lat, lon = route_points[ri]
                    s['route_coord'] = {'lat': round(lat, 6), 'lng': round(lon, 6)}
            if message:
                response['message'] = message
            if warning:
                response['warning'] = warning

            return Response(response)
        except (RequestException, RuntimeError) as exc:
            return Response(
                {'detail': f'OpenRouteService request failed: {exc}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )
