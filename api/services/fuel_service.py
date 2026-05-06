import csv
import os
from api.utils.distance_utils import haversine
from api.services.routing_service import RoutingService
import json


class FuelService:
    def __init__(self, data_path=None):
        # Prefer the provided assessment file if available
        workspace_provided = os.path.normpath(r"c:\Users\Shobhit Raj\Documents\Projects\Django\fuel-prices-for-be-assessment.csv")
        project_data_default = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(__file__)), '..', 'data', 'fuel-prices-for-be-assessment.csv'))
        fallback = data_path or os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(__file__)), '..', 'data', 'fuel_data.csv'))
        if os.path.exists(workspace_provided):
            self.data_path = workspace_provided
        elif os.path.exists(project_data_default):
            self.data_path = project_data_default
        else:
            self.data_path = fallback

        self._stations = None
        # in-memory city coord cache for lazy geocoding
        self._city_coord_cache = {}

        # Small predefined city coords for common large cities (city-level approximation)
        self.CITY_COORDS = {
            ("New York", "NY"): (40.7128, -74.0060),
            ("Los Angeles", "CA"): (34.0522, -118.2437),
            ("Chicago", "IL"): (41.8781, -87.6298),
            ("Houston", "TX"): (29.7604, -95.3698),
            ("Phoenix", "AZ"): (33.4484, -112.0740),
            ("Philadelphia", "PA"): (39.9526, -75.1652),
            ("San Antonio", "TX"): (29.4241, -98.4936),
            ("San Diego", "CA"): (32.7157, -117.1611),
            ("Dallas", "TX"): (32.7767, -96.7970),
            ("San Jose", "CA"): (37.3382, -121.8863),
            ("Austin", "TX"): (30.2672, -97.7431),
            ("Jacksonville", "FL"): (30.3322, -81.6557),
            ("Fort Worth", "TX"): (32.7555, -97.3308),
            ("Columbus", "OH"): (39.9612, -82.9988),
            ("Charlotte", "NC"): (35.2271, -80.8431),
            ("San Francisco", "CA"): (37.7749, -122.4194),
            ("Indianapolis", "IN"): (39.7684, -86.1581),
            ("Seattle", "WA"): (47.6062, -122.3321),
            ("Denver", "CO"): (39.7392, -104.9903),
            ("Washington", "DC"): (38.9072, -77.0369),
            ("Boston", "MA"): (42.3601, -71.0589),
            ("El Paso", "TX"): (31.7619, -106.4850),
            ("Nashville", "TN"): (36.1627, -86.7816),
            ("Detroit", "MI"): (42.3314, -83.0458),
            ("Oklahoma City", "OK"): (35.4676, -97.5164),
            ("Portland", "OR"): (45.5051, -122.6750),
            ("Las Vegas", "NV"): (36.1699, -115.1398),
        }

    def load_fuel_data(self):
        if self._stations is not None:
            return self._stations
        stations = []
        path = os.path.normpath(self.data_path)
        if not os.path.exists(path):
            raise FileNotFoundError(f'Fuel data file not found at {path}')

        with open(path, newline='', encoding='utf-8') as fh:
            reader = csv.DictReader(fh)
            headers = [h.lower() for h in (reader.fieldnames or [])]

            # If explicit latitude/longitude columns exist, use them directly
            if 'latitude' in headers and 'longitude' in headers and 'price' in headers:
                for r in reader:
                    try:
                        stations.append({
                            'city': r.get('city') or r.get('City') or '',
                            'state': r.get('state') or r.get('State') or '',
                            'lat': float(r['latitude']),
                            'lon': float(r['longitude']),
                            'price': float(r['price']),
                            'name': r.get('city/state') or r.get('city') or r.get('Truckstop Name') or r.get('name') or ''
                        })
                    except Exception:
                        continue
            else:
                # Aggregate stations at city-level (no mass geocoding)
                # Prefer `Retail Price` or `price` column
                city_col = None
                state_col = None
                price_col = None
                for h in reader.fieldnames:
                    lh = h.lower()
                    if 'city' in lh and city_col is None:
                        city_col = h
                    if 'state' in lh and state_col is None:
                        state_col = h
                    if 'price' in lh or 'retail' in lh:
                        price_col = h

                # Build aggregation: choose min price for the city (conservative)
                agg = {}
                for r in reader:
                    city = (r.get(city_col) or '').strip() if city_col else ''
                    state = (r.get(state_col) or '').strip() if state_col else ''
                    if not city and not state:
                        continue
                    key = (city, state)
                    try:
                        price_val = float(r.get(price_col)) if price_col and r.get(price_col) else None
                    except Exception:
                        price_val = None
                    if price_val is None:
                        continue
                    if key not in agg:
                        agg[key] = {'city': city, 'state': state, 'price': price_val, 'count': 1}
                    else:
                        # keep minimum price seen for the city
                        if price_val < agg[key]['price']:
                            agg[key]['price'] = price_val
                        agg[key]['count'] += 1

                for (city, state), info in agg.items():
                    stations.append({
                        'city': city,
                        'state': state,
                        'lat': None,
                        'lon': None,
                        'price': float(info['price']),
                        'name': f"{city}, {state}" if city or state else ''
                    })

        # Make ordering deterministic for tests and reproducibility
        try:
            stations.sort(key=lambda x: (x.get('state') or '', x.get('city') or ''))
        except Exception:
            pass

        self._stations = stations
        return stations

    def get_city_coords(self, city, state, allow_geocode=False):
        if not city and not state:
            return None
        key = (city, state)
        # check predefined mapping
        if key in self.CITY_COORDS:
            return self.CITY_COORDS[key]
        # check in-memory cache
        if key in self._city_coord_cache:
            return self._city_coord_cache[key]
        # optionally perform lazy geocode
        if allow_geocode:
            try:
                geocoder = RoutingService()
                latlon = geocoder.geocode_address(f"{city}, {state}")
                self._city_coord_cache[key] = latlon
                return latlon
            except Exception:
                return None
        return None

    def find_cheapest_within(self, lat, lon, radius_miles=20):
        stations = self.load_fuel_data()
        best = None
        skipped = 0
        for s in stations:
            slat = s.get('lat')
            slon = s.get('lon')
            if slat is None or slon is None:
                coords = self.get_city_coords(s.get('city'), s.get('state'), allow_geocode=False)
                if coords:
                    slat, slon = coords
                else:
                    # skip stations without resolvable coords to avoid mass geocoding
                    skipped += 1
                    continue
            d = haversine((lat, lon), (slat, slon))
            if d <= radius_miles:
                if best is None or s['price'] < best['price']:
                    best = s.copy()
                    best['distance'] = d
        if skipped:
            print(f"Skipped stations without coords: {skipped}")
        return best
