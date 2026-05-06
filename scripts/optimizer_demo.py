"""Run a simple demo of OptimizationService and print human-readable outputs.

Run from project root:
    python scripts/optimizer_demo.py
"""
import os
import sys

# Ensure project root is importable when running this script
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api.services.optimization_service import OptimizationService


class MockFuelService:
    def __init__(self, stations):
        self._stations = stations

    def load_fuel_data(self):
        return self._stations

    def get_city_coords(self, city, state, allow_geocode=False):
        return None


def build_route(total_miles, segment_miles=10):
    delta = segment_miles / 69.0
    steps = max(2, int(total_miles / segment_miles) + 1)
    pts = [(0.0 + i * delta, 0.0) for i in range(steps)]
    return pts


def print_result(title, route, stops, warning=None):
    print('\n' + '=' * 60)
    print(title)
    total_distance = sum(
        ((route[i][0] - route[i - 1][0]) ** 2 + (route[i][1] - route[i - 1][1]) ** 2) ** 0.5
        for i in range(1, len(route))
    ) * 69.0  # approximate back to miles
    print(f"Route points: {len(route)}  (approx distance: {total_distance:.2f} mi)")
    if warning:
        print("WARNING:", warning)
    print(f"Stops planned: {len(stops)}")
    for i, s in enumerate(stops, 1):
        print(f" {i}. {s.get('city','')} {s.get('state','')} — dist_from_start: {s.get('distance_from_start')} mi, gallons: {s.get('gallons')}, price: {s.get('price')}, cost: {s.get('cost')}")
    # print a short route preview (first 5 points)
    preview = route[:5]
    print('Route preview (first 5 points):')
    for p in preview:
        print(f"  lat: {p[0]:.6f}, lon: {p[1]:.6f}")


def scenario_no_refuel():
    route = build_route(400)
    fs = MockFuelService([])
    opt = OptimizationService(fs)
    stops, warning = opt.optimize(route)
    print_result('Scenario: No refuel needed (400 mi)', route, stops, warning)


def scenario_long_route():
    route = build_route(800)

    def station_at(miles, name, price=3.5):
        lat = miles / 69.0
        return {'city': name, 'state': 'TS', 'lat': lat, 'lon': 0.0, 'price': price, 'name': name}

    stations = [station_at(100, 'A', 3.8), station_at(300, 'B', 3.6), station_at(600, 'C', 3.9)]
    fs = MockFuelService(stations)
    opt = OptimizationService(fs)
    stops, warning = opt.optimize(route)
    print_result('Scenario: Long route with stations (800 mi)', route, stops, warning)


def scenario_unreachable():
    route = build_route(900)
    stations = [{'city': 'StartVille', 'state': 'TS', 'lat': 0.5, 'lon': 0.0, 'price': 3.5, 'name': 'StartVille'}]
    fs = MockFuelService(stations)
    opt = OptimizationService(fs)
    stops, warning = opt.optimize(route)
    print_result('Scenario: Unreachable (900 mi, only near-start station)', route, stops, warning)


def main():
    scenario_no_refuel()
    scenario_long_route()
    scenario_unreachable()


if __name__ == '__main__':
    main()
