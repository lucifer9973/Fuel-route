import unittest
from api.services.optimization_service import OptimizationService


class MockFuelService:
    def __init__(self, stations):
        self._stations = stations

    def load_fuel_data(self):
        return self._stations

    def get_city_coords(self, city, state, allow_geocode=False):
        return None


def build_route(total_miles, segment_miles=10):
    # Create a straight-line northward route where 1 degree latitude ~= 69 miles
    delta = segment_miles / 69.0
    steps = max(2, int(total_miles / segment_miles) + 1)
    pts = [(0.0 + i * delta, 0.0) for i in range(steps)]
    return pts


class OptimizationServiceTests(unittest.TestCase):
    def test_no_refuel_needed(self):
        # route under default max range (500 miles)
        route = build_route(400)
        # no stations present
        fs = MockFuelService([])
        opt = OptimizationService(fs)
        stops, warning = opt.optimize(route)
        self.assertEqual(stops, [])
        self.assertIsNone(warning)
        # Additional check: no stops implies no cost and no gallons
        total_cost = sum(s.get('cost', 0) for s in stops)
        total_gallons = sum(s.get('gallons', 0) for s in stops)
        self.assertEqual(total_cost, 0)
        self.assertEqual(total_gallons, 0)

    def test_plan_stops_on_long_route(self):
        # 800 mile route; provide stations along the route at 100mi, 300mi, 600mi
        route = build_route(800)
        def station_at(miles, name, price=3.5):
            lat = miles / 69.0
            return {'city': name, 'state': 'TS', 'lat': lat, 'lon': 0.0, 'price': price, 'name': name}

        stations = [station_at(100, 'A', 3.8), station_at(300, 'B', 3.6), station_at(600, 'C', 3.9)]
        fs = MockFuelService(stations)
        opt = OptimizationService(fs)
        stops, warning = opt.optimize(route)

        # Expect at least one stop and no unreachable warning (stations cover route)
        self.assertTrue(len(stops) >= 1)
        self.assertIsNone(warning)

        # Ensure stops reference provided city names and distances are increasing
        cities = [s['city'] for s in stops]
        for c in cities:
            self.assertIn(c, {'A', 'B', 'C'})

        dists = [float(s['distance_from_start']) for s in stops]
        self.assertEqual(sorted(dists), dists)

        # Gallons and cost sanity checks
        for s in stops:
            self.assertGreater(s['gallons'], 0)
            # cost should equal rounded gallons * price (rounded to 2 decimals)
            expected_cost = round(round(float(s['gallons']), 2) * float(s['price']), 2)
            self.assertAlmostEqual(s['cost'], expected_cost, places=2)

    def test_unreachable_warning_when_no_forward_stations(self):
        # 900 mile route but stations only in the very beginning (within 100mi)
        route = build_route(900)
        stations = [{'city': 'StartVille', 'state': 'TS', 'lat': 0.5, 'lon': 0.0, 'price': 3.5, 'name': 'StartVille'}]
        fs = MockFuelService(stations)
        opt = OptimizationService(fs)
        stops, warning = opt.optimize(route)

        # Since no stations sufficiently ahead to complete the route, optimizer should warn
        self.assertIsInstance(warning, str)
        self.assertIn('Unable to find', warning)
        # If stops exist, they should be located near start and not sufficient to reach end
        if stops:
            for s in stops:
                self.assertLessEqual(float(s['distance_from_start']), 150.0)


if __name__ == '__main__':
    unittest.main()


#to run test directly on the endpoint, use:
'''$body = @{ start = 'New York, NY'; end = 'Los Angeles, CA' } | ConvertTo-Json
$res = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/route/' -Method Post -ContentType 'application/json' -Body $body
$res | Select-Object distance_miles,total_cost
$res.fuel_stops | Select-Object city,state,distance_from_start,gallons,price,cost,@{Name='route_lat';Expression={$_.route_coord.lat}},@{Name='route_lng';Expression={$_.route_coord.lng}} | Format-Table -AutoSize)'''